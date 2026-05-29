import pandas as pd


def read_uploaded_file(uploaded_file) -> pd.DataFrame | None:
    """Read CSV, XLSX, or DOCX into a DataFrame."""
    if uploaded_file is None:
        return None

    ext = uploaded_file.name.rsplit(".", 1)[-1].lower()

    if ext == "csv":
        return pd.read_csv(uploaded_file)

    if ext == "xlsx":
        return pd.read_excel(uploaded_file, engine="openpyxl")

    if ext == "xls":
        return pd.read_excel(uploaded_file, engine="xlrd")

    if ext == "docx":
        try:
            from docx import Document
            doc = Document(uploaded_file)
            data = []
            for table in doc.tables:
                for row in table.rows:
                    data.append([cell.text.strip() for cell in row.cells])
            if len(data) > 1:
                return pd.DataFrame(data[1:], columns=data[0])
        except Exception as e:
            raise ValueError(f"Could not read DOCX table: {e}")

    return None