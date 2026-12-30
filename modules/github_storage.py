
import base64
import requests
import streamlit as st

from datetime import datetime
from zoneinfo import ZoneInfo


# =========================================================
# 1. CONFIGURACIÓN
# =========================================================

def obtener_configuracion():

    try:
        token = st.secrets["GITHUB_TOKEN"]
        repositorio = st.secrets["GITHUB_REPO"]
        rama = st.secrets.get("GITHUB_BRANCH", "main")

        return token, repositorio, rama

    except Exception as error:

        raise ValueError(
            "Faltan configuraciones de GitHub en Streamlit Secrets. "
            "Verifica GITHUB_TOKEN y GITHUB_REPO."
        ) from error


def obtener_headers():

    token, _, _ = obtener_configuracion()

    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }


def construir_url(ruta):

    _, repositorio, _ = obtener_configuracion()

    return (
        f"https://api.github.com/repos/"
        f"{repositorio}/contents/{ruta}"
    )


# =========================================================
# 2. DESCARGAR ARCHIVOS DESDE GITHUB
# =========================================================

def descargar_archivo_github(ruta):

    _, _, rama = obtener_configuracion()

    # Ruta principal y compatibilidad con el archivo anterior.
    rutas_busqueda = [ruta]

    if ruta == RUTA_CONSUMO:
        rutas_busqueda.append(
            "data/CONSUMO/consumo_rio_loa.xlsx"
        )

    for ruta_actual in rutas_busqueda:

        url = construir_url(ruta_actual)

        respuesta = requests.get(
            url,
            headers=obtener_headers(),
            params={"ref": rama},
            timeout=60
        )

        if respuesta.status_code == 404:
            continue

        if respuesta.status_code != 200:

            raise Exception(
                f"Error al consultar {ruta_actual}: "
                f"{respuesta.status_code} - {respuesta.text}"
            )

        datos = respuesta.json()

        if (
            datos.get("encoding") == "base64"
            and datos.get("content")
        ):

            contenido = datos["content"].replace("\n", "")

            archivo_bytes = base64.b64decode(contenido)

            if archivo_bytes:
                return archivo_bytes

        download_url = datos.get("download_url")

        if not download_url:

            raise Exception(
                f"GitHub no proporcionó una URL de descarga "
                f"para el archivo {ruta_actual}."
            )

        respuesta_archivo = requests.get(
            download_url,
            headers={
                "Authorization": obtener_headers()["Authorization"],
                "Accept": "application/octet-stream"
            },
            timeout=120
        )

        if respuesta_archivo.status_code != 200:

            raise Exception(
                f"No fue posible descargar el archivo original: "
                f"{respuesta_archivo.status_code}"
            )

        contenido = respuesta_archivo.content

        if not contenido:

            raise Exception(
                f"El archivo descargado está vacío: {ruta_actual}"
            )

        return contenido

    return None


# =========================================================
# 3. CONVERTIR ARCHIVOS A BYTES
# =========================================================

def convertir_a_bytes(contenido):

    if isinstance(contenido, bytes):
        return contenido

    if isinstance(contenido, (bytearray, memoryview)):
        return bytes(contenido)

    if hasattr(contenido, "getvalue"):

        datos = contenido.getvalue()

        if isinstance(datos, bytes):
            return datos

    if hasattr(contenido, "read"):

        try:
            contenido.seek(0)
        except Exception:
            pass

        datos = contenido.read()

        if isinstance(datos, bytes):
            return datos

    raise TypeError(
        "El archivo debe enviarse en formato bytes. "
        "Puedes utilizar archivo.getvalue()."
    )


# =========================================================
# 4. SUBIR O ACTUALIZAR ARCHIVOS EN GITHUB
# =========================================================

def subir_archivo_github(
    ruta,
    contenido,
    mensaje="Actualización desde dashboard"
):

    _, _, rama = obtener_configuracion()

    # Compatibilidad con llamadas que envían primero
    # el archivo y después la ruta.

    if (
        hasattr(ruta, "getvalue")
        and isinstance(contenido, str)
    ):

        ruta, contenido = contenido, ruta

    if not isinstance(ruta, str):

        raise TypeError(
            "La ruta del archivo debe ser un texto."
        )

    contenido = convertir_a_bytes(contenido)

    if not contenido:

        raise ValueError(
            "El archivo seleccionado está vacío."
        )

    url = construir_url(ruta)
    headers = obtener_headers()

    respuesta_actual = requests.get(
        url,
        headers=headers,
        params={"ref": rama},
        timeout=60
    )

    sha = None

    if respuesta_actual.status_code == 200:

        sha = respuesta_actual.json().get("sha")

    elif respuesta_actual.status_code != 404:

        raise Exception(
            "No se pudo verificar el archivo en GitHub: "
            f"{respuesta_actual.status_code} - "
            f"{respuesta_actual.text}"
        )

    contenido_base64 = base64.b64encode(
        contenido
    ).decode("utf-8")

    datos = {
        "message": mensaje,
        "content": contenido_base64,
        "branch": rama
    }

    if sha:
        datos["sha"] = sha

    respuesta = requests.put(
        url,
        headers=headers,
        json=datos,
        timeout=180
    )

    if respuesta.status_code not in (200, 201):

        raise Exception(
            f"Error al guardar {ruta}: "
            f"{respuesta.status_code} - "
            f"{respuesta.text}"
        )

    # Limpiar todas las cachés después de guardar.
    st.cache_data.clear()

    return True


# =========================================================
# 5. OBTENER FECHA DE ÚLTIMA ACTUALIZACIÓN
# =========================================================

@st.cache_data(ttl=300)
def obtener_fecha_actualizacion_github(ruta):

    _, repositorio, rama = obtener_configuracion()

    url = (
        f"https://api.github.com/repos/"
        f"{repositorio}/commits"
    )

    respuesta = requests.get(
        url,
        headers=obtener_headers(),
        params={
            "path": ruta,
            "sha": rama,
            "per_page": 1
        },
        timeout=30
    )

    # Si la ruta general todavía no tiene commits,
    # consultar la ruta anterior como respaldo.

    if respuesta.status_code == 404 or (
        respuesta.status_code == 200
        and not respuesta.json()
    ):

        if ruta == RUTA_CONSUMO:

            url_anterior = (
                f"https://api.github.com/repos/"
                f"{repositorio}/commits"
            )

            respuesta = requests.get(
                url_anterior,
                headers=obtener_headers(),
                params={
                    "path": "data/CONSUMO/consumo_rio_loa.xlsx",
                    "sha": rama,
                    "per_page": 1
                },
                timeout=30
            )

        else:
            return None

    if respuesta.status_code == 404:
        return None

    if respuesta.status_code != 200:

        raise Exception(
            "No fue posible consultar la fecha de actualización "
            f"de {ruta}: {respuesta.status_code} - {respuesta.text}"
        )

    commits = respuesta.json()

    if not commits:
        return None

    fecha_commit = (
        commits[0]
        .get("commit", {})
        .get("committer", {})
        .get("date")
    )

    if not fecha_commit:

        fecha_commit = (
            commits[0]
            .get("commit", {})
            .get("author", {})
            .get("date")
        )

    if not fecha_commit:
        return None

    fecha_utc = datetime.fromisoformat(
        fecha_commit.replace("Z", "+00:00")
    )

    fecha_chile = fecha_utc.astimezone(
        ZoneInfo("America/Santiago")
    )

    return fecha_chile.strftime("%d/%m/%Y %H:%M")


# =========================================================
# 6. VERIFICAR CONEXIÓN CON GITHUB
# =========================================================

def verificar_conexion_github():

    try:

        _, repositorio, _ = obtener_configuracion()

        url = (
            f"https://api.github.com/repos/{repositorio}"
        )

        respuesta = requests.get(
            url,
            headers=obtener_headers(),
            timeout=30
        )

        if respuesta.status_code == 200:

            return True, "Conexión con GitHub exitosa."

        return False, (
            f"No se pudo conectar con GitHub. "
            f"Código: {respuesta.status_code}. "
            f"Detalle: {respuesta.text}"
        )

    except Exception as error:

        return False, str(error)


# =========================================================
# 7. RUTAS DE ARCHIVOS
# =========================================================

RUTA_MRP = "data/MRP/Planificacion_MRP.xlsm"

# Archivo general de consumo de las tres plantas.
RUTA_CONSUMO = "data/CONSUMO/consumo.xlsx"

RUTA_PRECIOS = "data/PRECIOS/precios_rio_loa.xlsx"
