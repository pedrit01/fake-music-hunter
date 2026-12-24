"""
Generadores de listas de prueba: XLSX y CSV en memoria, con la forma de las
listas reales (fila de título, cabecera en la segunda fila, columnas extra).
"""

import io
from typing import Optional

from openpyxl import Workbook


def xlsx_bytes(sheets: dict[str, list[list[Optional[object]]]]) -> bytes:
    """Un libro con una hoja por clave, en orden."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    for name, rows in sheets.items():
        worksheet = workbook.create_sheet(title=name)
        for row in rows:
            worksheet.append(row)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def csv_bytes(rows: list[list[str]], delimiter: str = ";", encoding: str = "utf-8") -> bytes:
    text = "\n".join(delimiter.join(row) for row in rows) + "\n"
    return text.encode(encoding)


# Las dos formas de las listas de ejemplo
HARDCORE_ROWS = [
    ["Hardcore internacional  /  200 temas", None, None, None],
    ["N.º", "Artista", "Tema", "Versión / edición"],
    [1, "The Stunned Guys", "Raise Cain", None],
    [2, "Tha Playah", "Mastah of Shock", "Angerfist Remix"],
    [3, "Tha Playah & DJ Mad Dog", "Enter the Time Machine", "DJ Mad Dog Mix"],
]

JARKO_ROWS = [
    ["Central y Masía   /   62 de jarko y 50 de newstyle   /   2007–2011", None, None, None, None, None, None],
    ["N.º", "Selección", "Año de la edición", "Artista", "Tema y versión", "Disco de referencia", "Fuente"],
    [1, "Jarko / hardcore nacional", 2009, "Javi Boss", "Violet Hardcore", "Violet Hardcore", "Consultar edición"],
    [6, "Jarko / hardcore nacional", 2009, "Bossma 7", "Heroes (DJ Juanma Remix)", "Print the Melody",
     "Consultar edición"],
]
