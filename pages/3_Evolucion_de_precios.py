
import streamlit as st
import pandas as pd
import plotly.express as px
import unicodedata
import re

from io import BytesIO

from modules.navegacion import configurar_navegacion
from modules.github_storage import (
    descargar_archivo_github,
    obtener_fecha_actualizacion_github,
    RUTA_PRECIOS,
    RUTA_MRP
)


# =====================================================
# 1. CONFIGURACIÓN GENERAL
# =====================================================

st.set_page_config(
    page_title="Evolución de precios | Río Loa",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

configurar_navegacion()

CENTRO_RIO_LOA = "E024"


# =====================================================
# 2. ESTILOS
# =====================================================

st.markdown("""
<style>
.stApp {
    background-color: #F4F7FB;
}

.plant-description {
    color: #64748B;
    font-size: 16px;
    margin-bottom: 20px;
}

div[data-testid="stMetric"] {
    background: white;
    padding: 16px;
    border-radius: 10px;
    border: 1px solid #E2E8F0;
}
</style>
""", unsafe_allow_html=True)


# =====================================================
# 3. FUNCIONES AUXILIARES
# =====================================================

def normalizar_encabezado(valor):

    texto = str(valor).strip().lower()

    texto = unicodedata.normalize(
        "NFKD", texto
    ).encode("ascii", "ignore").decode("ascii")

    return " ".join(texto.split())


def normalizar_codigo(valor):

    if pd.isna(valor):
        return ""

    codigo = str(valor).strip()

    if codigo.endswith(".0"):
        codigo = codigo[:-2]

    return codigo.upper()


def limpiar_texto(serie):

    return (
        serie.fillna("")
        .astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )


def normalizar_material(valor):

    if pd.isna(valor):
        return ""

    texto = str(valor).strip().upper()

    texto = unicodedata.normalize(
        "NFKD", texto
    ).encode("ascii", "ignore").decode("ascii")

    return " ".join(texto.split())


def convertir_numero_valor(valor):

    """
    Convierte números provenientes de Excel o SAP.
    Soporta números normales y formatos chilenos:
    1.234,56
    1234,56
    1,234.56
    """

    if pd.isna(valor):
        return None

    if isinstance(valor, (int, float)):
        return float(valor)

    texto = str(valor).strip()

    if not texto:
        return None

    texto = texto.replace(" ", "")
    texto = texto.replace("$", "")

    if "," in texto and "." in texto:

        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "")
            texto = texto.replace(",", ".")
        else:
            texto = texto.replace(",", "")

    elif "," in texto:

        texto = texto.replace(",", ".")

    try:
        return float(texto)
    except (TypeError, ValueError):
        return None


def convertir_numero(serie):

    return serie.apply(convertir_numero_valor)


def formato_numero(valor, decimales=2):

    if pd.isna(valor):
        return "—"

    return (
        f"{valor:,.{decimales}f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def unir_codigos(valores):

    codigos = set()

    for valor in valores:

        if pd.isna(valor):
            continue

        partes = str(valor).split("/")

        for parte in partes:

            codigo = parte.strip()

            if codigo:
                codigos.add(codigo)

    return " / ".join(sorted(codigos))


def extraer_codigo_proveedor(valor):

    if pd.isna(valor):
        return ""

    texto = str(valor).strip()

    coincidencia = re.match(r"^\s*(\d+)", texto)

    if coincidencia:
        return coincidencia.group(1)

    return ""


def extraer_nombre_proveedor(valor):

    if pd.isna(valor):
        return ""

    texto = str(valor).strip()

    nombre = re.sub(
        r"^\s*\d+\s*", "", texto
    ).strip()

    return nombre


def buscar_columna(encabezados, alternativas):

    """
    Busca una columna mediante diferentes nombres posibles.
    """

    encabezados_normalizados = [
        normalizar_encabezado(x)
        for x in encabezados
    ]

    for alternativa in alternativas:

        alternativa = normalizar_encabezado(alternativa)

        if alternativa in encabezados_normalizados:
            return encabezados_normalizados.index(alternativa)

    return None


def leer_maestro_hoja(excel, nombre_hoja, columnas):

    """
    Busca automáticamente la fila de encabezados de una hoja.
    columnas es un diccionario:
    nombre_salida: lista de posibles nombres del encabezado.
    """

    if nombre_hoja not in excel.sheet_names:
        return None

    original = pd.read_excel(
        excel,
        sheet_name=nombre_hoja,
        header=None
    )

    fila_encabezado = None
    posiciones = {}

    for i in range(min(len(original), 40)):

        encabezados = original.iloc[i].tolist()

        posiciones_temporales = {}

        for nombre_salida, alternativas in columnas.items():

            posicion = buscar_columna(
                encabezados,
                alternativas
            )

            if posicion is not None:
                posiciones_temporales[nombre_salida] = posicion

        if len(posiciones_temporales) == len(columnas):

            fila_encabezado = i
            posiciones = posiciones_temporales
            break

    if fila_encabezado is None:
        return None

    datos = original.iloc[fila_encabezado + 1:].copy()

    resultado = pd.DataFrame()

    for nombre_salida, posicion in posiciones.items():
        resultado[nombre_salida] = datos.iloc[:, posicion]

    return resultado


# =====================================================
# 4. CARGAR ARCHIVO DE PRECIOS
# =====================================================

@st.cache_data(ttl=60)
def cargar_precios():

    contenido = descargar_archivo_github(RUTA_PRECIOS)

    if contenido is None:
        raise Exception(
            "No se encontró el archivo de precios en GitHub."
        )

    df = pd.read_excel(
        BytesIO(contenido),
        sheet_name="Data",
        engine="openpyxl"
    )

    df.columns = [
        str(columna).strip()
        for columna in df.columns
    ]

    return df


# =====================================================
# 5. CARGAR MAESTROS DEL MRP
# =====================================================

@st.cache_data(ttl=60)
def cargar_maestros_mrp():

    contenido = descargar_archivo_github(RUTA_MRP)

    if contenido is None:
        raise Exception(
            "No se encontró el archivo MRP en GitHub."
        )

    excel = pd.ExcelFile(
        BytesIO(contenido),
        engine="openpyxl"
    )

    # -------------------------------------------------
    # 5.1 MAESTRO DE PROVEEDORES
    # -------------------------------------------------

    maestro_proveedores = None

    # Se prioriza la hoja Prov. valid.
    # Se consideran tanto Acreedor como el encabezado
    # escrito como Acrredor.

    hojas_proveedores = [
        "Prov. valid",
        "Prov valid",
        "Proveedores",
        "Prov. Valid"
    ]

    columnas_proveedores = {
        "Acreedor": [
            "Acreedor",
            "Acrredor"
        ],
        "Proveedor": [
            "Proveedor"
        ]
    }

    for nombre_hoja in hojas_proveedores:

        maestro_proveedores = leer_maestro_hoja(
            excel,
            nombre_hoja,
            columnas_proveedores
        )

        if maestro_proveedores is not None:
            break

    # Si no se encontró por nombre, buscar en las demás hojas.

    if maestro_proveedores is None:

        for nombre_hoja in excel.sheet_names:

            maestro_proveedores = leer_maestro_hoja(
                excel,
                nombre_hoja,
                columnas_proveedores
            )

            if maestro_proveedores is not None:
                break

    if maestro_proveedores is None:

        raise Exception(
            "No se encontró el maestro de proveedores. "
            "Se necesitan las columnas Acrredor/Acreedor y Proveedor."
        )

    maestro_proveedores["Acreedor"] = (
        maestro_proveedores["Acreedor"]
        .apply(normalizar_codigo)
    )

    maestro_proveedores["Proveedor"] = (
        maestro_proveedores["Proveedor"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    maestro_proveedores = maestro_proveedores[
        (maestro_proveedores["Acreedor"] != "")
        & (maestro_proveedores["Proveedor"] != "")
    ].drop_duplicates(
        subset=["Acreedor"],
        keep="first"
    )

    # -------------------------------------------------
    # 5.2 MAESTRO DE MATERIALES
    # -------------------------------------------------

    maestro_materiales = None

    columnas_materiales = {
        "Material": [
            "Material"
        ],
        "Descripción MRP": [
            "Descripción del material",
            "Descripcion del material",
            "Descripción MRP",
            "Descripcion MRP"
        ]
    }

    # Se prioriza NS porque contiene el maestro de materiales.

    hojas_materiales = [
        "NS",
        "MRP"
    ]

    for nombre_hoja in hojas_materiales:

        maestro_materiales = leer_maestro_hoja(
            excel,
            nombre_hoja,
            columnas_materiales
        )

        if maestro_materiales is not None:
            break

    if maestro_materiales is None:

        for nombre_hoja in excel.sheet_names:

            maestro_materiales = leer_maestro_hoja(
                excel,
                nombre_hoja,
                columnas_materiales
            )

            if maestro_materiales is not None:
                break

    if maestro_materiales is None:

        raise Exception(
            "No se encontró el maestro de materiales en el MRP. "
            "Se necesitan las columnas Material y Descripción del material."
        )

    maestro_materiales["Material"] = (
        maestro_materiales["Material"]
        .apply(normalizar_codigo)
    )

    maestro_materiales["Descripción MRP"] = (
        maestro_materiales["Descripción MRP"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    maestro_materiales = maestro_materiales[
        (maestro_materiales["Material"] != "")
        & (maestro_materiales["Descripción MRP"] != "")
    ].drop_duplicates(
        subset=["Material"],
        keep="first"
    )

    return maestro_proveedores, maestro_materiales


# =====================================================
# 6. BOTÓN DE ACTUALIZACIÓN
# =====================================================

col_actualizar, col_estado = st.columns([1, 3])

with col_actualizar:

    if st.button(
        "🔄 Actualizar datos",
        use_container_width=True
    ):

        cargar_precios.clear()
        cargar_maestros_mrp.clear()
        obtener_fecha_actualizacion_github.clear()

        st.rerun()


# =====================================================
# 7. CARGAR ARCHIVOS
# =====================================================

try:

    datos_originales = cargar_precios()

    maestro_proveedores, maestro_materiales = (
        cargar_maestros_mrp()
    )

except Exception as error:

    st.error(
        f"No fue posible cargar la información: {error}"
    )

    st.stop()


if datos_originales.empty:

    st.error(
        "El archivo de precios no contiene registros."
    )

    st.stop()


# =====================================================
# 8. VALIDAR COLUMNAS DEL EXCEL SAP
# =====================================================

columnas_requeridas = [
    "Fecha documento",
    "Centro",
    "Documento compras",
    "Proveedor/Centro suministrador",
    "Posición",
    "Material",
    "Texto breve",
    "Cantidad de pedido",
    "Unidad medida pedido",
    "Precio neto",
    "Moneda"
]

faltantes = [
    columna
    for columna in columnas_requeridas
    if columna not in datos_originales.columns
]

if faltantes:

    st.error(
        "Faltan columnas necesarias en el nuevo Excel SAP: "
        + ", ".join(faltantes)
    )

    st.stop()


# =====================================================
# 9. PREPARAR ARCHIVO DE PRECIOS
# =====================================================

datos = datos_originales.copy()

datos["Centro"] = (
    limpiar_texto(datos["Centro"])
    .str.upper()
)

datos = datos[
    datos["Centro"] == CENTRO_RIO_LOA
].copy()

if datos.empty:

    st.error(
        "No se encontraron registros del centro E024."
    )

    st.stop()


# -----------------------------------------------------
# 9.1 NORMALIZAR MATERIAL Y PROVEEDOR
# -----------------------------------------------------

datos["Material"] = (
    datos["Material"]
    .apply(normalizar_codigo)
)

datos["Codigo proveedor"] = (
    datos["Proveedor/Centro suministrador"]
    .apply(extraer_codigo_proveedor)
)

datos["Proveedor Excel"] = (
    datos["Proveedor/Centro suministrador"]
    .apply(extraer_nombre_proveedor)
)


# -----------------------------------------------------
# 9.2 DESCRIPCIÓN DEL MATERIAL
# -----------------------------------------------------

datos["Descripción Excel"] = limpiar_texto(
    datos["Texto breve"]
)


# -----------------------------------------------------
# 9.3 ORDEN DE COMPRA Y POSICIÓN
# -----------------------------------------------------

datos["Pedido"] = limpiar_texto(
    datos["Documento compras"]
)

datos["Posición"] = limpiar_texto(
    datos["Posición"]
)


# -----------------------------------------------------
# 9.4 MONEDA
# -----------------------------------------------------

datos["Moneda"] = (
    limpiar_texto(datos["Moneda"])
    .str.upper()
)


# -----------------------------------------------------
# 9.5 FECHA DEL DOCUMENTO
# -----------------------------------------------------

datos["Fecha"] = pd.to_datetime(
    datos["Fecha documento"],
    errors="coerce",
    dayfirst=True
)


# -----------------------------------------------------
# 9.6 CANTIDAD, PRECIO Y UNIDAD
# -----------------------------------------------------

datos["Cantidad"] = convertir_numero(
    datos["Cantidad de pedido"]
)

datos["Precio unitario"] = convertir_numero(
    datos["Precio neto"]
)

datos["Unidad medida"] = limpiar_texto(
    datos["Unidad medida pedido"]
)


# =====================================================
# 10. CRUCE CON EL MAESTRO DE PROVEEDORES
# =====================================================

maestro_proveedores_limpio = (
    maestro_proveedores.rename(
        columns={
            "Proveedor": "Nombre proveedor"
        }
    ).copy()
)

datos = datos.merge(
    maestro_proveedores_limpio,
    left_on="Codigo proveedor",
    right_on="Acreedor",
    how="left"
)

proveedores_sin_match = (
    datos.loc[
        datos["Nombre proveedor"].isna()
        & (datos["Codigo proveedor"] != ""),
        "Codigo proveedor"
    ]
    .drop_duplicates()
    .tolist()
)

datos["Nombre proveedor"] = (
    datos["Nombre proveedor"]
    .fillna("")
    .astype(str)
    .str.strip()
)

# Si no se encuentra el proveedor en el MRP,
# se utiliza el nombre del archivo SAP.

datos.loc[
    datos["Nombre proveedor"] == "",
    "Nombre proveedor"
] = datos.loc[
    datos["Nombre proveedor"] == "",
    "Proveedor Excel"
]

datos.loc[
    datos["Nombre proveedor"] == "",
    "Nombre proveedor"
] = datos.loc[
    datos["Nombre proveedor"] == "",
    "Codigo proveedor"
].apply(
    lambda x: (
        f"Proveedor no encontrado ({x})"
        if x
        else "Proveedor no identificado"
    )
)

datos = datos.drop(
    columns=["Acreedor"],
    errors="ignore"
)


# =====================================================
# 11. CRUCE CON EL MAESTRO DE MATERIALES
# =====================================================

datos = datos.merge(
    maestro_materiales,
    on="Material",
    how="left"
)

datos["Descripción"] = (
    datos["Descripción MRP"]
    .fillna("")
    .astype(str)
    .str.strip()
)

datos.loc[
    datos["Descripción"] == "",
    "Descripción"
] = datos.loc[
    datos["Descripción"] == "",
    "Descripción Excel"
]

datos["Descripción"] = (
    datos["Descripción"]
    .fillna("")
    .astype(str)
    .str.strip()
)

datos = datos[
    datos["Descripción"] != ""
].copy()

datos["Clave material"] = (
    datos["Material"].apply(normalizar_codigo)
)


# =====================================================
# 12. LIMPIAR REGISTROS
# =====================================================

datos = datos.dropna(
    subset=[
        "Material",
        "Fecha",
        "Cantidad",
        "Precio unitario"
    ]
)

datos = datos[
    (datos["Material"] != "")
    & (datos["Cantidad"] != 0)
    & (datos["Precio unitario"] > 0)
    & (datos["Pedido"] != "")
    & (datos["Moneda"] != "")
].copy()


if datos.empty:

    st.warning(
        "No existen registros válidos para analizar "
        "en el centro E024."
    )

    st.stop()


# =====================================================
# 13. CONSOLIDAR ÓRDENES DE COMPRA
# =====================================================

agrupacion = [
    "Clave material",
    "Pedido",
    "Posición",
    "Moneda",
    "Codigo proveedor",
    "Nombre proveedor",
    "Unidad medida"
]

datos_precios = (
    datos
    .groupby(
        agrupacion,
        dropna=False
    )
    .agg(
        Fecha=("Fecha", "min"),
        Cantidad=("Cantidad", "sum"),
        Precio_unitario=("Precio unitario", "first"),
        Codigos_material=("Material", unir_codigos),
        Descripción=("Descripción", "first")
    )
    .reset_index()
)

datos_precios = datos_precios.rename(
    columns={
        "Precio_unitario": "Precio unitario"
    }
)

datos_precios = datos_precios[
    (datos_precios["Cantidad"] != 0)
    & (datos_precios["Precio unitario"] > 0)
    & (datos_precios["Fecha"].notna())
].copy()

datos_precios = datos_precios.sort_values(
    "Fecha"
).reset_index(drop=True)


if datos_precios.empty:

    st.warning(
        "No existen precios unitarios válidos para mostrar."
    )

    st.stop()


# =====================================================
# 14. ENCABEZADO DE LA PÁGINA
# =====================================================

st.title("Evolución de precios")

st.markdown(
    '<div class="plant-description">'
    'Análisis histórico de precios de compra de materias '
    'primas de la planta Río Loa.'
    '</div>',
    unsafe_allow_html=True
)


# =====================================================
# 14.1 FECHA DE ÚLTIMA ACTUALIZACIÓN
# =====================================================

try:

    fecha_actualizacion = obtener_fecha_actualizacion_github(
        RUTA_PRECIOS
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
                <div style="font-size:30px; min-width:35px;">🕒</div>
                <div>
                    <div style="
                        color:#45627D;
                        font-size:13px;
                        font-weight:700;
                        letter-spacing:0.8px;
                        margin-bottom:5px;
                    ">
                        ÚLTIMA ACTUALIZACIÓN DE PRECIOS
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
            "No fue posible obtener la fecha de actualización "
            "del archivo de precios."
        )

except Exception:

    st.warning(
        "Fecha de actualización de precios no disponible."
    )


# =====================================================
# 14.2 ENCABEZADO RÍO LOA
# =====================================================

encabezado = (
    '<div style="'
    'background:linear-gradient(110deg,#238653 0%,#1C6658 48%,#123B56 100%);'
    'padding:35px;'
    'border-radius:16px;'
    'margin-bottom:25px;'
    '">'
    '<div style="'
    'color:#FFFFFF;'
    'font-size:13px;'
    'font-weight:700;'
    'letter-spacing:2px;'
    '">'
    'ANÁLISIS INDIVIDUAL'
    '</div>'
    '<div style="'
    'color:#FFFFFF;'
    'font-size:34px;'
    'font-weight:750;'
    'margin-top:20px;'
    '">'
    'RÍO LOA'
    '</div>'
    '<div style="'
    'color:#FFFFFF;'
    'font-size:17px;'
    'margin-top:20px;'
    '">'
    'Calama | Enaex Chile | Centro E024'
    '</div>'
    '</div>'
)

st.markdown(
    encabezado,
    unsafe_allow_html=True
)


# =====================================================
# 15. MATERIAS PRIMAS CON MAYORES VARIACIONES
# =====================================================

st.subheader(
    "Materias primas con mayores variaciones de precios"
)

st.markdown(
    "Se identifican las materias primas que presentan "
    "los mayores cambios entre su primer y último precio "
    "registrado, comparando siempre dentro de una misma moneda."
)

resultados_ranking = []

ranking_base = datos_precios.sort_values(
    "Fecha"
).copy()

for (clave_material, moneda), grupo in ranking_base.groupby(
    ["Clave material", "Moneda"]
):

    grupo = grupo.sort_values("Fecha")

    if len(grupo) < 2:
        continue

    primer_registro = grupo.iloc[0]
    ultimo_registro = grupo.iloc[-1]

    precio_inicial = primer_registro["Precio unitario"]
    precio_final = ultimo_registro["Precio unitario"]

    if precio_inicial <= 0:
        continue

    variacion = (
        (precio_final - precio_inicial)
        / precio_inicial
    ) * 100

    resultados_ranking.append({

        "Código(s)": unir_codigos(
            grupo["Codigos_material"]
        ),

        "Materia prima": primer_registro["Descripción"],

        "Moneda": moneda,

        "Precio inicial": precio_inicial,

        "Precio más reciente": precio_final,

        "Variación (%)": variacion,

        "Variación absoluta (%)": abs(variacion)

    })


ranking = pd.DataFrame(resultados_ranking)

if not ranking.empty:

    ranking = ranking.sort_values(
        "Variación absoluta (%)",
        ascending=False
    ).head(4).copy()

    ranking["Precio inicial"] = ranking[
        "Precio inicial"
    ].apply(
        lambda x: formato_numero(x, 2)
    )

    ranking["Precio más reciente"] = ranking[
        "Precio más reciente"
    ].apply(
        lambda x: formato_numero(x, 2)
    )

    ranking["Variación (%)"] = ranking[
        "Variación (%)"
    ].apply(
        lambda x: (
            f"+{formato_numero(x, 2)}%"
            if x > 0
            else f"{formato_numero(x, 2)}%"
        )
    )

    ranking = ranking[
        [
            "Código(s)",
            "Materia prima",
            "Moneda",
            "Precio inicial",
            "Precio más reciente",
            "Variación (%)"
        ]
    ]

    st.dataframe(
        ranking,
        use_container_width=True,
        hide_index=True
    )

else:

    st.info(
        "No hay suficientes registros para calcular "
        "variaciones de precios."
    )


st.divider()


# =====================================================
# 16. BUSCADOR DE MATERIAS PRIMAS
# =====================================================

st.subheader(
    "Análisis individual de materias primas"
)

st.markdown(
    "Busca una materia prima por su código o nombre "
    "para consultar la evolución de sus precios."
)

catalogo = (
    datos_precios
    .groupby(
        "Clave material",
        as_index=False
    )
    .agg(
        Descripción=("Descripción", "first"),
        Codigos_material=("Codigos_material", unir_codigos)
    )
)

catalogo = catalogo.sort_values(
    "Descripción"
).reset_index(drop=True)

catalogo["Etiqueta"] = (
    catalogo["Codigos_material"].astype(str)
    + " -- "
    + catalogo["Descripción"].astype(str)
)

busqueda = st.text_input(
    "Buscar materia prima",
    placeholder="Ingresa el código o nombre del material...",
    key="busqueda_precios_rio_loa"
)

catalogo_filtrado = catalogo.copy()

if busqueda.strip():

    catalogo_filtrado = catalogo_filtrado[
        catalogo_filtrado["Codigos_material"].str.contains(
            busqueda.strip(),
            case=False,
            na=False,
            regex=False
        )
        |
        catalogo_filtrado["Descripción"].str.contains(
            busqueda.strip(),
            case=False,
            na=False,
            regex=False
        )
    ].copy()


if catalogo_filtrado.empty:

    st.warning(
        "No se encontraron materias primas con esa búsqueda."
    )

    st.stop()


seleccion = st.selectbox(
    "Seleccionar materia prima",
    catalogo_filtrado["Etiqueta"].tolist(),
    key="selector_precios_rio_loa"
)

material_seleccionado = catalogo_filtrado.loc[
    catalogo_filtrado["Etiqueta"] == seleccion
].iloc[0]

clave_seleccionada = str(
    material_seleccionado["Clave material"]
).strip()

detalle = datos_precios.loc[
    datos_precios["Clave material"] == clave_seleccionada
].copy()

detalle = detalle.sort_values(
    "Fecha"
).reset_index(drop=True)


if detalle.empty:

    st.info(
        "No existen registros para la materia prima seleccionada."
    )

    st.stop()


st.markdown(
    f"### {material_seleccionado['Descripción']}"
)

st.caption(
    "Código(s) de material: "
    + str(material_seleccionado["Codigos_material"])
)


# =====================================================
# 17. INDICADORES DEL MATERIAL
# =====================================================

col1, col2, col3 = st.columns(3)

col1.metric(
    "Órdenes de compra",
    detalle["Pedido"].nunique()
)

col2.metric(
    "Primer registro",
    detalle["Fecha"].min().strftime("%d-%m-%Y")
)

col3.metric(
    "Último registro",
    detalle["Fecha"].max().strftime("%d-%m-%Y")
)


# =====================================================
# 18. MONEDAS DEL MATERIAL
# =====================================================

st.subheader(
    "Moneda de los precios registrados"
)

monedas = sorted(
    detalle["Moneda"]
    .dropna()
    .unique()
    .tolist()
)

columnas_monedas = st.columns(
    max(len(monedas), 1)
)

for i, moneda in enumerate(monedas):

    columnas_monedas[i].metric(
        "Moneda registrada",
        moneda
    )

st.caption(
    "Los precios se presentan en su moneda original. "
    "CLP y USD se muestran en escalas separadas."
)


# =====================================================
# 19. GRÁFICO DE EVOLUCIÓN DE PRECIOS
# =====================================================

st.subheader(
    "Evolución histórica de precios por orden de compra"
)

detalle_grafico = detalle.copy()

detalle_grafico["Fecha de OC"] = (
    detalle_grafico["Fecha"].dt.strftime("%d-%m-%Y")
)

detalle_grafico["Detalle OC"] = (
    "OC: "
    + detalle_grafico["Pedido"].astype(str)
    + " | Posición: "
    + detalle_grafico["Posición"].astype(str)
    + " | Proveedor: "
    + detalle_grafico["Nombre proveedor"].astype(str)
)

figura = px.line(
    detalle_grafico,
    x="Fecha",
    y="Precio unitario",
    color="Moneda",
    facet_row="Moneda",
    markers=True,
    hover_name="Detalle OC",
    hover_data={
        "Fecha": False,
        "Fecha de OC": True,
        "Pedido": True,
        "Posición": True,
        "Nombre proveedor": True,
        "Cantidad": True,
        "Unidad medida": True,
        "Precio unitario": ":,.2f",
        "Moneda": True
    },
    labels={
        "Fecha": "Fecha del documento",
        "Precio unitario": "Precio neto",
        "Moneda": "Moneda"
    },
    color_discrete_map={
        "CLP": "#245A91",
        "USD": "#D97706"
    }
)

figura.update_traces(
    mode="lines+markers",
    line=dict(width=3),
    marker=dict(size=9)
)

figura.update_layout(
    height=max(430, 300 * len(monedas)),
    plot_bgcolor="white",
    paper_bgcolor="white",
    font=dict(
        family="Arial",
        size=12,
        color="#334155"
    ),
    hovermode="closest",
    showlegend=False,
    margin=dict(
        l=20,
        r=20,
        t=35,
        b=30
    )
)

figura.update_xaxes(
    title_text="Fecha del documento",
    showgrid=True,
    gridcolor="#E2E8F0",
    tickformat="%d-%m-%Y"
)

figura.update_yaxes(
    title_text="Precio neto",
    showgrid=True,
    gridcolor="#E2E8F0",
    tickformat=",.2f"
)

st.plotly_chart(
    figura,
    use_container_width=True
)


# =====================================================
# 20. TABLA DE DETALLE DE ÓRDENES DE COMPRA
# =====================================================

st.subheader(
    "Detalle de órdenes de compra"
)

st.markdown(
    "A continuación se presentan los registros utilizados "
    "para construir el gráfico de evolución de precios."
)

tabla_detalle = detalle[
    [
        "Codigos_material",
        "Descripción",
        "Pedido",
        "Posición",
        "Fecha",
        "Cantidad",
        "Unidad medida",
        "Precio unitario",
        "Moneda",
        "Nombre proveedor"
    ]
].copy()

tabla_detalle = tabla_detalle.rename(
    columns={
        "Codigos_material": "Código(s) de material",
        "Descripción": "Nombre del material",
        "Pedido": "N.º de OC",
        "Posición": "Posición OC",
        "Fecha": "Fecha del documento",
        "Cantidad": "Cantidad de pedido",
        "Unidad medida": "Unidad de medida",
        "Precio unitario": "Precio neto",
        "Moneda": "Moneda",
        "Nombre proveedor": "Proveedor"
    }
)

tabla_detalle = tabla_detalle.sort_values(
    "Fecha del documento",
    ascending=True
)

tabla_detalle["Fecha del documento"] = (
    tabla_detalle["Fecha del documento"]
    .dt.strftime("%d-%m-%Y")
)

tabla_detalle["Precio neto"] = (
    tabla_detalle["Precio neto"]
    .apply(lambda x: formato_numero(x, 2))
)

tabla_detalle["Cantidad de pedido"] = (
    tabla_detalle["Cantidad de pedido"]
    .apply(lambda x: formato_numero(x, 2))
)

st.dataframe(
    tabla_detalle,
    use_container_width=True,
    hide_index=True
)


# =====================================================
# 21. PROVEEDORES SIN COINCIDENCIA
# =====================================================

if proveedores_sin_match:

    with st.expander(
        "Revisar códigos de proveedores sin coincidencia"
    ):

        st.warning(
            "Algunos códigos de proveedor del Excel SAP "
            "no se encontraron en la columna Acreedor/Acrredor "
            "del MRP. Para esos registros se muestra el nombre "
            "disponible en el Excel SAP."
        )

        st.dataframe(
            pd.DataFrame({
                "Código de proveedor sin coincidencia":
                proveedores_sin_match
            }),
            use_container_width=True,
            hide_index=True
        )


# =====================================================
# 22. PIE DE PÁGINA
# =====================================================

st.markdown(
    '<div style="'
    'text-align:center;'
    'color:#8492A6;'
    'font-size:12px;'
    'margin-top:45px;'
    'padding:15px;'
    '">'
    'ENAEX CHILE | EVOLUCIÓN DE PRECIOS DE MATERIAS PRIMAS'
    ' | RÍO LOA'
    '</div>',
    unsafe_allow_html=True
)
