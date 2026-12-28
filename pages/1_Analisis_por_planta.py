import pandas as pd
import streamlit as st
import plotly.express as px

from modules.navegacion import configurar_navegacion
from modules.mrp_reader import cargar_mrp
from modules.github_storage import (
    obtener_fecha_actualizacion_github,
    RUTA_MRP
)


# =====================================================
# 1. CONFIGURACIÓN GENERAL
# =====================================================

st.set_page_config(
    page_title="Análisis por planta | Enaex",
    page_icon="🏭",
    layout="wide",
    initial_sidebar_state="expanded"
)

configurar_navegacion()

CENTRO_RIO_LOA = "E024"


# =====================================================
# 2. DISEÑO
# =====================================================

st.markdown("""
<style>

.stApp {
    background-color: #F4F7FB;
}

.plant-header {
    background: linear-gradient(110deg, #123454, #24669A);
    padding: 28px;
    border-radius: 14px;
    margin-bottom: 20px;
    color: white;
}

.plant-header h2 {
    color: white;
    margin: 0;
    font-size: 30px;
}

.plant-header p {
    color: #DCEAF7;
    margin-top: 8px;
    margin-bottom: 0;
}

.section-title {
    color: #173F63;
    font-weight: 700;
}

div[data-testid="stMetric"] {
    background-color: white;
    border: 1px solid #E2E8F0;
    padding: 18px;
    border-radius: 12px;
}

div[data-testid="stVerticalBlockBorderWrapper"] {
    border-radius: 12px;
}

</style>
""", unsafe_allow_html=True)


# =====================================================
# 3. FUNCIONES AUXILIARES
# =====================================================

def normalizar_texto(serie):

    return (
        serie.fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
    )


def convertir_numero_chileno(valor):

    if valor is None:
        return float("nan")

    if pd.isna(valor):
        return float("nan")

    if isinstance(valor, (int, float)):
        return float(valor)

    texto = str(valor).strip()

    if texto in ["", "-", "—", "None"]:
        return float("nan")

    texto = texto.replace(" ", "")

    # Formato chileno: 1.234,56
    if "," in texto and "." in texto:
        texto = texto.replace(".", "").replace(",", ".")

    elif "," in texto:
        texto = texto.replace(",", ".")

    try:
        return float(texto)

    except (ValueError, TypeError):
        return float("nan")


def convertir_numerico(df, columnas):

    df = df.copy()

    for columna in columnas:

        if columna in df.columns:

            df[columna] = df[columna].apply(
                convertir_numero_chileno
            )

    return df


def mostrar_tabla(df, columnas):

    disponibles = [
        columna
        for columna in columnas
        if columna in df.columns
    ]

    if df.empty:

        st.info(
            "No hay registros disponibles para mostrar."
        )

        return

    st.dataframe(
        df[disponibles],
        use_container_width=True,
        hide_index=True
    )


def formato_numero(valor, decimales=2):

    return (
        f"{valor:,.{decimales}f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


# =====================================================
# 4. ENCABEZADO Y FECHA DE ACTUALIZACIÓN
# =====================================================

st.title("Análisis por planta")

st.markdown(
    "Análisis de planificación, consumo y nivel de servicio "
    "de materias primas de Río Loa."
)

try:

    fecha_actualizacion = obtener_fecha_actualizacion_github(
        RUTA_MRP
    )

    if fecha_actualizacion:

        st.markdown(
            f"""
            <div style="
                display:flex;
                align-items:center;
                gap:16px;
                background:linear-gradient(110deg,#E4EFF9,#F0F6FC);
                border-left:5px solid #24669A;
                padding:16px 22px;
                border-radius:10px;
                margin-top:12px;
                margin-bottom:20px;
                box-shadow:0 2px 6px rgba(18,52,84,0.08);
            ">
                <div style="font-size:30px;min-width:35px;">🕒</div>
                <div>
                    <div style="
                        color:#45627D;
                        font-size:13px;
                        font-weight:700;
                        letter-spacing:0.8px;
                        margin-bottom:5px;
                    ">
                        ÚLTIMA ACTUALIZACIÓN DEL MRP
                    </div>
                    <div style="
                        color:#123454;
                        font-size:20px;
                        font-weight:700;
                    ">
                        {fecha_actualizacion}
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    else:

        st.warning(
            "No fue posible obtener la fecha de actualización del MRP."
        )

except Exception as error:

    st.warning(
        f"Fecha de actualización del MRP no disponible: {error}"
    )


# =====================================================
# 5. ACTUALIZACIÓN MANUAL
# =====================================================

if st.button(
    "🔄 Actualizar datos",
    use_container_width=False
):

    cargar_mrp.clear()
    st.cache_data.clear()

    st.rerun()


# =====================================================
# 6. CARGA DEL MRP
# =====================================================

try:

    with st.spinner("Consultando información del MRP..."):

        datos_mrp, hojas_mrp = cargar_mrp()

except Exception as error:

    st.error(
        f"No fue posible cargar el MRP desde GitHub: {error}"
    )

    st.stop()


# =====================================================
# 7. VALIDACIÓN DE COLUMNAS
# =====================================================

COLUMNAS_NECESARIAS = [
    "Centro",
    "Material",
    "Descripción del material",
    "UM",
    "MMPP Activa",
    "Riesgo MMPP",
    "NS Corregido",
    "Consumo X̄",
    "Stock Actual",
    "Stock Óptimo",
    "Stock Seguridad",
    "Stock Máximo",
    "Cob. [Meses]",
    "Cobertura a [Días]"
]

faltantes = [
    columna
    for columna in COLUMNAS_NECESARIAS
    if columna not in datos_mrp.columns
]

if faltantes:

    st.error(
        "Faltan columnas necesarias en el MRP: "
        + ", ".join(faltantes)
    )

    st.stop()


# =====================================================
# 8. FILTRAR RÍO LOA
# =====================================================

datos_mrp = datos_mrp.copy()

datos_mrp["Centro"] = normalizar_texto(
    datos_mrp["Centro"]
)

datos_rio_loa = datos_mrp[
    datos_mrp["Centro"] == CENTRO_RIO_LOA
].copy()

if datos_rio_loa.empty:

    st.warning(
        "No se encontraron materias primas del centro E024."
    )

    st.stop()


# =====================================================
# 9. FILTRAR MATERIAS PRIMAS ACTIVAS
# =====================================================

datos_rio_loa["MMPP Activa"] = normalizar_texto(
    datos_rio_loa["MMPP Activa"]
)

datos_activos = datos_rio_loa[
    datos_rio_loa["MMPP Activa"].isin(
        ["SI", "SÍ", "1", "TRUE", "X"]
    )
].copy()

if datos_activos.empty:

    st.warning(
        "No se identificaron materias primas activas "
        "para el centro E024."
    )

    st.stop()


# =====================================================
# 10. CONVERSIÓN DE COLUMNAS NUMÉRICAS
# =====================================================

COLUMNAS_NUMERICAS = [
    "Riesgo MMPP",
    "Consumo X̄",
    "Stock Actual",
    "Stock Óptimo",
    "Stock Seguridad",
    "Stock Máximo",
    "Cob. [Meses]",
    "Cobertura a [Días]",
    "Sobrestock [%]"
]

datos_activos = convertir_numerico(
    datos_activos,
    COLUMNAS_NUMERICAS
)

datos_activos["NS Corregido"] = normalizar_texto(
    datos_activos["NS Corregido"]
)



# =====================================================
# 11. ENCABEZADO DE RÍO LOA
# =====================================================

st.markdown(
    """
    <div style="
        background: linear-gradient(110deg, #238653 0%, #1C6658 48%, #123B56 100%);
        padding: 30px;
        border-radius: 14px;
        margin-bottom: 20px;
        color: white;
        min-height: 140px;
        box-sizing: border-box;
    ">
        <div style="
            font-size: 13px;
            font-weight: bold;
            letter-spacing: 2px;
            color: #FFFFFF;
            margin-bottom: 26px;
        ">
            ANÁLISIS INDIVIDUAL
        </div>

        <h2 style="
            color: #FFFFFF;
            font-size: 30px;
            font-weight: 700;
            margin-top: 0;
            margin-bottom: 24px;
        ">
            RÍO LOA
        </h2>

        <p style="
            color: #FFFFFF;
            font-size: 15px;
            margin: 0;
        ">
            Calama | Enaex Chile | Centro E024
        </p>
    </div>
    """,
    unsafe_allow_html=True
)



# =====================================================
# 12. CÁLCULO DEL NIVEL DE SERVICIO
#     FÓRMULA EXACTA DE EXCEL
# =====================================================

datos_ns = datos_mrp.copy()

datos_ns["Centro"] = normalizar_texto(
    datos_ns["Centro"]
)

datos_ns["MMPP Activa"] = normalizar_texto(
    datos_ns["MMPP Activa"]
)

datos_ns["NS Corregido"] = normalizar_texto(
    datos_ns["NS Corregido"]
)

datos_ns = datos_ns[
    (datos_ns["Centro"] == CENTRO_RIO_LOA)
    & (
        datos_ns["MMPP Activa"].isin(
            ["SI", "SÍ", "1", "TRUE", "X"]
        )
    )
    & (
        datos_ns["NS Corregido"].isin(
            ["EB", "SB", "BB"]
        )
    )
].copy()


# Convertir riesgo conservando los valores faltantes.

datos_ns["Riesgo MMPP"] = datos_ns[
    "Riesgo MMPP"
].apply(convertir_numero_chileno)


# Sumas de riesgos.

riesgo_eb = datos_ns.loc[
    datos_ns["NS Corregido"] == "EB",
    "Riesgo MMPP"
].sum()

riesgo_sb = datos_ns.loc[
    datos_ns["NS Corregido"] == "SB",
    "Riesgo MMPP"
].sum()

riesgo_bb = datos_ns.loc[
    datos_ns["NS Corregido"] == "BB",
    "Riesgo MMPP"
].sum()


# Denominador.

riesgo_total = (
    riesgo_eb
    + riesgo_sb
    + riesgo_bb
)


# Fórmula original de Excel.

if riesgo_total > 0:

    nivel_servicio = (
        (riesgo_eb + 0.5 * riesgo_sb)
        / riesgo_total
    ) * 100

else:

    nivel_servicio = 0.0


# Distribución para el gráfico.

conteo = (
    datos_ns["NS Corregido"]
    .value_counts()
    .reindex(
        ["EB", "SB", "BB"],
        fill_value=0
    )
)

total_clasificados = int(conteo.sum())


# =====================================================
# 13. COBERTURA Y ALERTAS
# =====================================================

# Convertir la cobertura a valores numéricos.
# Los vacíos y datos no válidos se mantienen como NaN.

cobertura_dias = pd.to_numeric(
    datos_activos["Cobertura a [Días]"],
    errors="coerce"
)

# Identificar únicamente coberturas informadas.

materias_con_cobertura = cobertura_dias.notna()

# Contar materias primas con cobertura menor a 10 días.
# No considerar valores vacíos como cero.

materias_criticas = (
    materias_con_cobertura
    & (cobertura_dias < 10)
)

alertas = int(materias_criticas.sum())


# =====================================================
# 14. GRÁFICO Y RESUMEN DE INVENTARIO
# =====================================================

st.divider()

col_grafico, col_resumen = st.columns(
    [1, 1],
    gap="medium"
)


# -----------------------------------------------------
# 14.1 GRÁFICO DE DONA
# -----------------------------------------------------

with col_grafico:

    st.subheader(
        "Distribución del nivel de servicio"
    )

    grafico_df = pd.DataFrame({
        "Clasificación": ["EB", "SB", "BB"],
        "Cantidad": [
            int(conteo["EB"]),
            int(conteo["SB"]),
            int(conteo["BB"])
        ]
    })

    grafico_df = grafico_df[
        grafico_df["Cantidad"] > 0
    ]

    if not grafico_df.empty:

        fig = px.pie(
            grafico_df,
            names="Clasificación",
            values="Cantidad",
            hole=0.48,
            color="Clasificación",
            color_discrete_map={
                "EB": "#16A34A",
                "SB": "#3B82F6",
                "BB": "#EF4444"
            }
        )

        fig.update_traces(
            textposition="inside",
            texttemplate="%{label}<br>%{percent:.1%}",
            textfont_size=12,
            marker=dict(
                line=dict(
                    color="white",
                    width=2
                )
            )
        )

        fig.update_layout(
            height=340,
            margin=dict(
                l=10,
                r=10,
                t=15,
                b=10
            ),
            legend=dict(
                orientation="v",
                yanchor="middle",
                y=0.5,
                xanchor="left",
                x=1
            )
        )

        st.plotly_chart(
            fig,
            use_container_width=True,
            config={"displayModeBar": False}
        )

    else:

        st.info(
            "No hay clasificaciones EB, SB o BB para mostrar."
        )


# -----------------------------------------------------
# 14.2 RESUMEN DE INVENTARIO
# -----------------------------------------------------

with col_resumen:

    st.subheader("Resumen de inventario")

    with st.container(border=True):

        st.metric(
            "Materias primas",
            f"{len(datos_activos):,}".replace(",", ".")
        )

    with st.container(border=True):

        st.metric(
            "Nivel de servicio",
            f"{nivel_servicio:.1f}%".replace(".", ",")
        )

    with st.container(border=True):

        st.metric(
            "Materias con cobertura menor a 10 días",
            alertas
        )


# =====================================================
# 15. DESGLOSE DEL CÁLCULO DEL NIVEL DE SERVICIO
# =====================================================

with st.expander(
    "Ver detalle del cálculo del nivel de servicio"
):

    st.markdown(
        "**Riesgo MMPP considerado en el cálculo**"
    )

    detalle_riesgos = pd.DataFrame({
        "Clasificación": ["EB", "SB", "BB"],
        "Cantidad de materiales": [
            int(conteo["EB"]),
            int(conteo["SB"]),
            int(conteo["BB"])
        ],
        "Riesgo MMPP": [
            riesgo_eb,
            riesgo_sb,
            riesgo_bb
        ]
    })

    st.dataframe(
        detalle_riesgos,
        use_container_width=True,
        hide_index=True
    )

    col_a, col_b = st.columns(2)

    with col_a:

        st.metric(
            "Riesgo total",
            formato_numero(riesgo_total)
        )

    with col_b:

        st.metric(
            "Nivel de servicio exacto",
            f"{nivel_servicio:.2f}%".replace(".", ",")
        )

    st.caption(
        "Fórmula: (Riesgo EB + 0,5 × Riesgo SB) "
        "/ (Riesgo EB + Riesgo SB + Riesgo BB) × 100."
    )

    st.divider()

    st.markdown("**Validación de los datos utilizados**")

    st.write(
        f"Centro considerado: {CENTRO_RIO_LOA}"
    )

    st.write(
        f"Materias primas activas clasificadas: {total_clasificados}"
    )

    st.write(
        f"Registros activos del centro: {len(datos_activos)}"
    )

    st.write(
        f"Registros incluidos en el cálculo: {len(datos_ns)}"
    )

    if datos_ns["Riesgo MMPP"].isna().any():

        st.warning(
            "Existen registros con Riesgo MMPP vacío o no numérico. "
            "Revisa las fórmulas y los valores guardados en el Excel."
        )

    if (
        abs(riesgo_eb - 867) < 0.001
        and abs(riesgo_sb - 549) < 0.001
        and abs(riesgo_bb - 349) < 0.001
    ):

        st.success(
            "Los riesgos EB, SB y BB coinciden con el MRP "
            "que fue revisado: 867, 549 y 349."
        )

    st.caption(
        "Los totales pueden cambiar cuando se carga una nueva versión del MRP."
    )


# =====================================================
# 16. CINCO MATERIAS PRIMAS CON MENOR STOCK
# =====================================================

st.divider()

st.subheader("Materias primas con menor stock")

st.caption(
    "Se muestran las cinco materias primas activas "
    "con menor cantidad disponible en stock actual."
)

menor_stock = datos_activos.dropna(
    subset=["Stock Actual"]
).copy()

menor_stock = menor_stock.sort_values(
    by="Stock Actual",
    ascending=True
).head(5)

mostrar_tabla(
    menor_stock,
    [
        "Material",
        "Descripción del material",
        "UM",
        "Stock Actual",
        "Stock Seguridad",
        "Stock Óptimo",
        "Cobertura a [Días]"
    ]
)


# =====================================================
# 17. MATERIAS PRIMAS CON MENOR CONSUMO
#     Y MAYOR COBERTURA
# =====================================================

st.divider()

st.subheader(
    "Materias primas con menor consumo y mayor cobertura"
)

st.caption(
    "Se priorizan las materias primas con menor consumo "
    "promedio y, en caso de empate, mayor cobertura."
)

menor_consumo = datos_activos.dropna(
    subset=[
        "Consumo X̄",
        "Cobertura a [Días]"
    ]
).copy()

menor_consumo = menor_consumo.sort_values(
    by=[
        "Consumo X̄",
        "Cobertura a [Días]"
    ],
    ascending=[
        True,
        False
    ]
).head(5)

mostrar_tabla(
    menor_consumo,
    [
        "Material",
        "Descripción del material",
        "UM",
        "Consumo X̄",
        "Stock Actual",
        "Cobertura a [Días]",
        "Cob. [Meses]"
    ]
)


# =====================================================
# 18. ALERTAS DE COBERTURA
# =====================================================

st.divider()

st.subheader("Alertas de cobertura de inventario")

materias_criticas_df = datos_activos[
    materias_criticas
].copy()

materias_criticas_df = materias_criticas_df.sort_values(
    by="Cobertura a [Días]",
    ascending=True
)

if not materias_criticas_df.empty:

    st.error(
        f"⚠️ ¡ATENCIÓN! Se identificaron "
        f"{len(materias_criticas_df)} materias primas "
        "con menos de 10 días de cobertura."
    )

    for _, fila in materias_criticas_df.iterrows():

        with st.container(border=True):

            st.markdown(
                f"### 🔴 Material {fila['Material']}"
            )

            st.write(
                fila["Descripción del material"]
            )

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Cobertura",
                f"{fila['Cobertura a [Días]']:.2f} días"
            )

            col2.metric(
                "Stock actual",
                (
                    formato_numero(fila["Stock Actual"])
                    if pd.notna(fila["Stock Actual"])
                    else "Sin información"
                )
            )

            col3.metric(
                "Consumo promedio",
                (
                    formato_numero(fila["Consumo X̄"])
                    if pd.notna(fila["Consumo X̄"])
                    else "Sin información"
                )
            )

            if (
                "Comentario" in fila.index
                and pd.notna(fila["Comentario"])
                and str(fila["Comentario"]).strip()
            ):

                st.caption(
                    f"Comentario: {fila['Comentario']}"
                )

else:

    st.success(
        "No se identificaron materias primas "
        "con menos de 10 días de cobertura."
    )


# =====================================================
# 19. CONSULTA INDIVIDUAL DE MATERIAS PRIMAS
# =====================================================

st.divider()

st.subheader(
    "Consulta individual de materias primas"
)

materiales_disponibles = sorted(
    datos_activos["Material"]
    .dropna()
    .astype(str)
    .unique()
    .tolist()
)

if materiales_disponibles:

    material_seleccionado = st.selectbox(
        "Selecciona una materia prima",
        options=materiales_disponibles,
        index=None,
        placeholder="Buscar por código de material..."
    )

    if material_seleccionado:

        detalle = datos_activos[
            datos_activos["Material"].astype(str)
            == material_seleccionado
        ]

        if not detalle.empty:

            fila = detalle.iloc[0]

            st.markdown(
                f"### {fila['Descripción del material']}"
            )

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Stock actual",
                (
                    formato_numero(fila["Stock Actual"])
                    if pd.notna(fila["Stock Actual"])
                    else "Sin información"
                )
            )

            col2.metric(
                "Consumo promedio",
                (
                    formato_numero(fila["Consumo X̄"])
                    if pd.notna(fila["Consumo X̄"])
                    else "Sin información"
                )
            )

            col3.metric(
                "Cobertura en días",
                (
                    f"{fila['Cobertura a [Días]']:.2f}"
                    if pd.notna(fila["Cobertura a [Días]"])
                    else "Sin información"
                )
            )

            mostrar_tabla(
                detalle,
                datos_activos.columns.tolist()
            )


# =====================================================
# 20. PIE DE PÁGINA
# =====================================================

st.divider()

st.markdown(
    """
    <div style="
        text-align:center;
        color:#8492A6;
        font-size:12px;
        padding:15px;
    ">
        ENAEX CHILE | RÍO LOA | CENTRO E024
        <br>
        Dashboard de gestión de materias primas
    </div>
    """,
    unsafe_allow_html=True
)

