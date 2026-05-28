import shutil
from pathlib import Path

from database import DB_PATH, IMAGES_DIR, get_connection, initialize_database


BASE_DIR = Path(__file__).resolve().parent
IMPORT_FILE = BASE_DIR / "import data.xlsx"

IMAGE_BY_PRODUCT = {
    "аквалорсофт": "aqualor_soft.jpg",
    "антигриппинмакс": "AntiGripp.jpg",
    "арбидол": "arbidol.jpg",
    "доктормом": "dr_mom.jpg",
    "кетанов": "ketanov.jpg",
    "левомеколь": "levomekol.jpg",
    "лизобакт": "lizobakt.jpg",
    "мирамистин": "miramistin.jpg",
    "нурофен": "nurofen.jpg",
}


def normalize_title(value):
    return str(value or "").strip().lower().replace(" ", "").replace("_", "")


def find_column(headers, variants):
    normalized_items = [(normalize_title(header), index) for index, header in enumerate(headers)]
    normalized_headers = {header: index for header, index in normalized_items}
    for variant in variants:
        key = normalize_title(variant)
        if key in normalized_headers:
            return normalized_headers[key]
        for header, index in normalized_items:
            if key and key in header:
                return index
    return None


def get_cell(row, index, default=""):
    if index is None or index >= len(row):
        return default
    value = row[index]
    return default if value is None else value


def to_float(value, default=0.0):
    try:
        if isinstance(value, str):
            value = value.replace("%", "").replace(",", ".").strip()
        return float(value)
    except (TypeError, ValueError):
        return default


def find_product_image(product_name, image_value, source_dir):
    image_name = str(image_value or "").strip()
    if not image_name:
        image_name = IMAGE_BY_PRODUCT.get(normalize_title(product_name), "")
    if not image_name:
        return None

    source_path = source_dir / image_name
    if not source_path.exists():
        target_path = IMAGES_DIR / image_name
        if target_path.exists():
            return f"images/{target_path.name}"
        return None

    IMAGES_DIR.mkdir(exist_ok=True)
    target_path = IMAGES_DIR / source_path.name
    if not target_path.exists() or target_path.stat().st_size != source_path.stat().st_size:
        shutil.copyfile(source_path, target_path)
    return f"images/{target_path.name}"


def import_excel_to_database(file_path=IMPORT_FILE):
    initialize_database()
    file_path = Path(file_path)
    if not file_path.exists():
        return 0

    try:
        from openpyxl import load_workbook
    except ImportError as error:
        raise RuntimeError("Для импорта Excel нужен пакет openpyxl.") from error

    workbook = load_workbook(file_path, data_only=True)
    worksheet = workbook.active
    rows = list(worksheet.iter_rows(values_only=True))
    if not rows:
        return 0

    headers = rows[0]
    type_index = find_column(headers, ["тип", "тип продукции", "product_type", "type"])
    name_index = find_column(headers, ["название", "наименование", "product", "name"])
    composition_index = find_column(headers, ["состав", "описание", "composition", "description"])
    price_index = find_column(headers, ["стоимость", "цена", "price", "cost"])
    discount_index = find_column(headers, ["скидка", "discount"])
    image_index = find_column(headers, ["изображение", "фото", "картинка", "image", "photo"])

    if name_index is None:
        raise RuntimeError("В Excel не найдена колонка с названием товара.")

    file_stat = file_path.stat()
    imported_count = 0
    with get_connection() as connection:
        cursor = connection.cursor()
        history = cursor.execute("SELECT * FROM import_history WHERE id = 1").fetchone()
        if (
            history
            and history["file_name"] == file_path.name
            and history["file_size"] == file_stat.st_size
            and history["file_mtime"] == file_stat.st_mtime
        ):
            return 0

        cursor.execute("DELETE FROM order_items")
        cursor.execute("DELETE FROM products")

        seen_products = set()
        for row in rows[1:]:
            name = str(get_cell(row, name_index)).strip()
            if not name:
                continue
            product_key = normalize_title(name)
            if product_key in seen_products:
                continue
            seen_products.add(product_key)

            type_name = str(get_cell(row, type_index, "Без типа")).strip() or "Без типа"
            composition = str(get_cell(row, composition_index, "")).strip()
            price = to_float(get_cell(row, price_index, 0))
            discount = to_float(get_cell(row, discount_index, 0))
            image_path = find_product_image(
                name,
                get_cell(row, image_index, ""),
                file_path.parent,
            )

            cursor.execute(
                "INSERT OR IGNORE INTO product_types(name) VALUES (?)",
                (type_name,),
            )
            cursor.execute("SELECT id FROM product_types WHERE name = ?", (type_name,))
            type_id = cursor.fetchone()[0]

            cursor.execute(
                """
                INSERT INTO products(type_id, name, composition, price, discount, image_path)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (type_id, name, composition, price, discount, image_path),
            )
            imported_count += 1
        cursor.execute(
            """
            INSERT INTO import_history(id, file_name, file_size, file_mtime, imported_at)
            VALUES (1, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET
                file_name = excluded.file_name,
                file_size = excluded.file_size,
                file_mtime = excluded.file_mtime,
                imported_at = CURRENT_TIMESTAMP
            """,
            (file_path.name, file_stat.st_size, file_stat.st_mtime),
        )
        connection.commit()
    return imported_count


if __name__ == "__main__":
    count = import_excel_to_database()
    print(f"Импортировано товаров: {count}")
    print(f"База данных: {DB_PATH}")
