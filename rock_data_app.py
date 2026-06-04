import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from scipy import stats

# ==========================================
# 1. 页面及全局设置
# ==========================================
st.set_page_config(layout="wide", page_title="岩石力学实验数据分析系统")
st.title("🪨 岩石力学应力-应变交互分析工具")

def generate_mock_rock_data():
    """生成模拟的岩石单轴压缩应力-应变数据"""
    strain = np.linspace(0, 0.02, 500)
    stress = np.zeros_like(strain)
    for i, e in enumerate(strain):
        if e < 0.003:
            stress[i] = 800 * (e ** 1.5)
        elif e < 0.012:
            stress[i] = stress[i-1] + (e - strain[i-1]) * 2500
        elif e < 0.015:
            stress[i] = stress[i-1] + (e - strain[i-1]) * 1000 * (0.015 - e) / 0.003
        else:
            stress[i] = stress[i-1] - (e - strain[i-1]) * 6000
    stress += np.random.normal(0, 0.15, len(stress))
    return pd.DataFrame({"Strain": strain, "Stress_MPa": np.maximum(stress, 0)})

# ==========================================
# 2. 数据处理与导入模块
# ==========================================
with st.sidebar:
    st.header("📁 数据导入")
    uploaded_file = st.file_uploader("上传实验数据 (CSV格式)", type=['csv'])
    use_mock_data = st.checkbox("使用内置模拟数据测试", value=True if uploaded_file is None else False)

if uploaded_file is not None:
    st.sidebar.markdown("---")
    st.sidebar.subheader("🛠️ 数据清洗设置")
    skip_rows = st.sidebar.number_input("跳过开头的说明文字 (行数)", min_value=0, value=0, step=1)
    
    try:
        # 使用标准模式读取，适应绝大多数仪器导出的CSV
        df = pd.read_csv(uploaded_file, encoding='utf-8', skiprows=skip_rows)
    except UnicodeDecodeError:
        uploaded_file.seek(0)
        df = pd.read_csv(uploaded_file, encoding='gbk', skiprows=skip_rows)
    except Exception as e:
        st.error(f"🚨 读取文件失败，请检查文件格式。详细错误: {e}")
        st.stop()
        
    cols = df.columns.tolist()
    st.sidebar.subheader("🎯 指定数据列")
    
    # 【新功能】：智能识别“应变”和“应力”列，免去手动选择的麻烦
    default_strain_idx = 0
    default_stress_idx = 1 if len(cols) > 1 else 0
    for i, col in enumerate(cols):
        if "应变" in col or "strain" in col.lower():
            default_strain_idx = i
        if "应力" in col or "stress" in col.lower():
            default_stress_idx = i
            
    strain_col = st.sidebar.selectbox("选择应变列 (X轴)", cols, index=default_strain_idx)
    stress_col = st.sidebar.selectbox("选择应力列 (Y轴)", cols, index=default_stress_idx)
    
    df_selected = df[[strain_col, stress_col]].copy()
    df_selected.columns = ["Strain", "Stress_MPa"]
    
    # 强制转换为数字，非数字（如单位、字母）变成空值，然后剔除
    df_selected["Strain"] = pd.to_numeric(df_selected["Strain"], errors='coerce')
    df_selected["Stress_MPa"] = pd.to_numeric(df_selected["Stress_MPa"], errors='coerce')
    df_selected = df_selected.dropna()
    df = df_selected

elif use_mock_data:
    df = generate_mock_rock_data()
else:
    st.warning("👈 请在左侧侧边栏上传数据文件或勾选使用模拟数据。")
    st.stop()

# ==========================================
# 3. 终极防崩溃检查
# ==========================================
if df.empty:
    st.error("🚨 数据全部为空！你选中的这两列里没有有效的数字。请在左侧侧边栏重新选择正确的【应力】和【应变】列！")
    st.stop()

max_strain = float(df["Strain"].max())
min_strain = float(df["Strain"].min())
peak_stress = float(df["Stress_MPa"].max())

if max_strain == min_strain:
    st.error("🚨 X轴数据完全没有变化（可能全是0）！无法生成选区滑块。请在左侧重新选择正确的【应变列】！")
    st.stop()

# ==========================================
# 4. 核心交互与图表渲染
# ==========================================
col_chart, col_control = st.columns([3, 1])

with col_control:
    st.header("📊 力学参数计算")
    st.metric("峰值强度 $\sigma_c$ (MPa)", f"{peak_stress:.2f}")
    st.markdown("---")
    
    st.subheader("🎯 弹性模量区间选择")
    
    # 安全计算滑块默认值
    val_min = min_strain + (max_strain - min_strain) * 0.2
    val_max = min_strain + (max_strain - min_strain) * 0.5
    
    selected_range = st.slider(
        "应变 (Strain) 范围",
        min_value=min_strain,
        max_value=max_strain,
        value=(val_min, val_max),
        format="%.5f"
    )

    mask = (df["Strain"] >= selected_range[0]) & (df["Strain"] <= selected_range[1])
    fit_data = df[mask]

    if len(fit_data) > 2:
        slope, intercept, r_value, p_value, std_err = stats.linregress(
            fit_data["Strain"], fit_data["Stress_MPa"]
        )
        E_GPa = slope / 1000  
        r_squared = r_value ** 2

        st.metric("弹性模量 $E$ (GPa)", f"{E_GPa:.2f}")
        st.success(f"拟合优度 $R^2$: **{r_squared:.4f}**")
        st.caption(f"拟合方程: $\sigma = {slope:.0f}\epsilon + {intercept:.2f}$")
    else:
        st.warning("⚠️ 选区内数据点过少，无法拟合。")
        slope, intercept = 0, 0

with col_chart:
    st.header("📈 应力-应变曲线")
    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=df["Strain"], y=df["Stress_MPa"],
        mode='lines', name='原始实验数据',
        line=dict(color='rgba(150, 150, 150, 0.6)', width=2)
    ))

    fig.add_trace(go.Scatter(
        x=fit_data["Strain"], y=fit_data["Stress_MPa"],
        mode='lines', name='选中线弹性区',
        line=dict(color='#1f77b4', width=4)
    ))

    if len(fit_data) > 2:
        fit_x = np.array([selected_range[0], selected_range[1]])
        fit_y = slope * fit_x + intercept
        fig.add_trace(go.Scatter(
            x=fit_x, y=fit_y,
            mode='lines', name='线性拟合线',
            line=dict(color='red', width=2, dash='dash')
        ))

    fig.update_layout(
        xaxis_title="轴向应变 $\epsilon$",
        yaxis_title="轴向应力 $\sigma$ (MPa)",
        hovermode="x unified",
        margin=dict(l=0, r=0, t=30, b=0),
        legend=dict(x=0.02, y=0.98, bgcolor="rgba(255,255,255,0.8)")
    )
    
    st.plotly_chart(fig, use_container_width=True)