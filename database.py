import os
import sqlite3
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "pharmacy.db"
RESOURCES_DIR = BASE_DIR / "resources"
IMAGES_DIR = BASE_DIR / "images"


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    RESOURCES_DIR.mkdir(exist_ok=True)
    IMAGES_DIR.mkdir(exist_ok=True)

    with get_connection() as connection:
        cursor = connection.cursor()
        cursor.executescript(
            """
            CREATE TABLE IF NOT EXISTS roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role_id INTEGER NOT NULL,
                login TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                full_name TEXT NOT NULL,
                FOREIGN KEY (role_id) REFERENCES roles(id)
            );

            CREATE TABLE IF NOT EXISTS product_types (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                composition TEXT NOT NULL DEFAULT '',
                price REAL NOT NULL DEFAULT 0,
                discount REAL NOT NULL DEFAULT 0,
                image_path TEXT,
                FOREIGN KEY (type_id) REFERENCES product_types(id)
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                customer_name TEXT NOT NULL DEFAULT '',
                customer_phone TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'new',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER,
                quantity INTEGER NOT NULL DEFAULT 1,
                price REAL NOT NULL DEFAULT 0,
                FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS import_history (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                file_name TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                file_mtime REAL NOT NULL,
                imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        ensure_order_columns(cursor)
        seed_base_data(cursor)
        connection.commit()


def ensure_order_columns(cursor):
    cursor.execute("PRAGMA table_info(orders)")
    columns = {row["name"] for row in cursor.fetchall()}
    if "customer_phone" not in columns:
        cursor.execute("ALTER TABLE orders ADD COLUMN customer_phone TEXT NOT NULL DEFAULT ''")


def seed_base_data(cursor):
    for role_name in ("user", "manager", "admin"):
        cursor.execute("INSERT OR IGNORE INTO roles(name) VALUES (?)", (role_name,))

    default_users = [
        ("user", "user", "user", "Иванов Иван Иванович"),
        ("manager", "manager", "manager", "Петров Петр Петрович"),
        ("admin", "admin", "admin", "Сидорова Анна Сергеевна"),
    ]
    for role_name, login, password, full_name in default_users:
        cursor.execute("SELECT id FROM roles WHERE name = ?", (role_name,))
        role_id = cursor.fetchone()[0]
        cursor.execute(
            """
            INSERT OR IGNORE INTO users(role_id, login, password, full_name)
            VALUES (?, ?, ?, ?)
            """,
            (role_id, login, password, full_name),
        )

    for type_name in ("Лекарства", "Витамины", "Медицинские изделия"):
        cursor.execute(
            "INSERT OR IGNORE INTO product_types(name) VALUES (?)",
            (type_name,),
        )

def seed_sample_products():
    with get_connection() as connection:
        cursor = connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM products")
        if cursor.fetchone()[0] > 0:
            return

        sample_products = [
            ("Лекарства", "Парацетамол", "Парацетамол, вспомогательные вещества", 95.0, 5.0),
            ("Витамины", "Витамин C", "Аскорбиновая кислота", 180.0, 12.0),
            ("Медицинские изделия", "Бинт стерильный", "Марля хлопковая", 45.0, 0.0),
        ]
        for type_name, name, composition, price, discount in sample_products:
            cursor.execute("SELECT id FROM product_types WHERE name = ?", (type_name,))
            type_id = cursor.fetchone()[0]
            cursor.execute(
                """
                INSERT INTO products(type_id, name, composition, price, discount, image_path)
                VALUES (?, ?, ?, ?, ?, NULL)
                """,
                (type_id, name, composition, price, discount),
            )
        connection.commit()


def authenticate_user(login, password):
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT users.id, users.login, users.full_name, roles.name AS role
            FROM users
            JOIN roles ON roles.id = users.role_id
            WHERE users.login = ? AND users.password = ?
            """,
            (login, password),
        ).fetchone()


def get_product_types():
    with get_connection() as connection:
        return connection.execute(
            "SELECT id, name FROM product_types ORDER BY name"
        ).fetchall()


def get_products(search_text="", type_id=None, sort_order="asc"):
    sort_sql = "DESC" if sort_order == "desc" else "ASC"
    params = []
    where_parts = []

    if search_text:
        like_text = f"%{search_text.lower()}%"
        where_parts.append(
            """
            (
                LOWER(products.name) LIKE ?
                OR LOWER(products.composition) LIKE ?
                OR LOWER(product_types.name) LIKE ?
            )
            """
        )
        params.extend([like_text, like_text, like_text])

    if type_id:
        where_parts.append("products.type_id = ?")
        params.append(type_id)

    where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""

    with get_connection() as connection:
        return connection.execute(
            f"""
            SELECT
                products.id,
                products.type_id,
                product_types.name AS type_name,
                products.name,
                products.composition,
                products.price,
                products.discount,
                products.image_path
            FROM products
            JOIN product_types ON product_types.id = products.type_id
            {where_sql}
            ORDER BY products.price {sort_sql}, products.name ASC
            """,
            params,
        ).fetchall()


def get_product(product_id):
    with get_connection() as connection:
        return connection.execute(
            "SELECT * FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()


def add_product(type_id, name, composition, price, discount, image_path):
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO products(type_id, name, composition, price, discount, image_path)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (type_id, name, composition, price, discount, image_path),
        )
        connection.commit()


def update_product(product_id, type_id, name, composition, price, discount, image_path):
    with get_connection() as connection:
        connection.execute(
            """
            UPDATE products
            SET type_id = ?, name = ?, composition = ?, price = ?, discount = ?, image_path = ?
            WHERE id = ?
            """,
            (type_id, name, composition, price, discount, image_path, product_id),
        )
        connection.commit()


def delete_product(product_id):
    product = get_product(product_id)
    with get_connection() as connection:
        connection.execute("DELETE FROM products WHERE id = ?", (product_id,))
        connection.commit()

    if product and product["image_path"]:
        delete_image_file(product["image_path"])


def delete_image_file(image_path):
    if not image_path:
        return

    full_path = BASE_DIR / image_path
    try:
        if full_path.exists() and full_path.parent == IMAGES_DIR:
            os.remove(full_path)
    except OSError:
        pass


def create_order(customer_name, customer_phone, user_id, items):
    if not items:
        raise ValueError("Корзина пуста.")

    with get_connection() as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO orders(user_id, customer_name, customer_phone, status)
            VALUES (?, ?, ?, 'new')
            """,
            (user_id, customer_name, customer_phone),
        )
        order_id = cursor.lastrowid

        for item in items:
            cursor.execute(
                """
                INSERT INTO order_items(order_id, product_id, quantity, price)
                VALUES (?, ?, ?, ?)
                """,
                (
                    order_id,
                    item["product_id"],
                    item["quantity"],
                    item["price"],
                ),
            )

        connection.commit()
        return order_id


def get_orders():
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT orders.id, orders.customer_name, orders.customer_phone,
                   orders.status, orders.created_at,
                   users.full_name AS user_name,
                   COALESCE(SUM(order_items.quantity * order_items.price), 0) AS total,
                   COALESCE(
                       GROUP_CONCAT(
                           COALESCE(products.name, 'Товар удален') || ' x' || order_items.quantity,
                           ', '
                       ),
                       ''
                   ) AS items
            FROM orders
            LEFT JOIN users ON users.id = orders.user_id
            LEFT JOIN order_items ON order_items.order_id = orders.id
            LEFT JOIN products ON products.id = order_items.product_id
            GROUP BY orders.id
            ORDER BY orders.created_at DESC
            """
        ).fetchall()


def get_order_items(order_id):
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT
                order_items.quantity,
                order_items.price,
                order_items.quantity * order_items.price AS total,
                COALESCE(products.name, 'Товар удален') AS product_name
            FROM order_items
            LEFT JOIN products ON products.id = order_items.product_id
            WHERE order_items.order_id = ?
            ORDER BY order_items.id
            """,
            (order_id,),
        ).fetchall()


def update_order_status(order_id, status):
    with get_connection() as connection:
        connection.execute(
            "UPDATE orders SET status = ? WHERE id = ?",
            (status, order_id),
        )
        connection.commit()
