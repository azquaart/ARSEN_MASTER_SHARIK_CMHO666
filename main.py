import shutil
import shutil
import sys
import uuid
from pathlib import Path

from database import (
    BASE_DIR,
    IMAGES_DIR,
    RESOURCES_DIR,
    add_product,
    authenticate_user,
    create_order,
    delete_image_file,
    delete_product,
    get_order_items,
    get_orders,
    get_product,
    get_product_types,
    get_products,
    initialize_database,
    seed_sample_products,
    update_order_status,
    update_product,
)
from import_to_db import IMPORT_FILE, import_excel_to_database


try:
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QIcon, QPixmap
    from PyQt6.QtWidgets import (
        QApplication,
        QComboBox,
        QDialog,
        QDoubleSpinBox,
        QFileDialog,
        QFormLayout,
        QGridLayout,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLineEdit,
        QMainWindow,
        QMessageBox,
        QPushButton,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )
except ImportError as error:
    raise SystemExit("Для запуска приложения установите PyQt6: pip install PyQt6") from error


APP_TITLE = "Жар-птица"
PLACEHOLDER_IMAGE = RESOURCES_DIR / "picture.png"
LOGO_IMAGE = RESOURCES_DIR / "logo.png"
ICON_IMAGE = RESOURCES_DIR / "icon.ico"
ORDER_STATUSES = {
    "new": "Новый",
    "processing": "В обработке",
    "ready": "Готов к выдаче",
    "completed": "Выдан",
    "cancelled": "Отменен",
}


def show_error(parent, text):
    QMessageBox.critical(parent, "Ошибка", text)


def relative_image_path(path):
    try:
        return str(Path(path).resolve().relative_to(BASE_DIR)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def image_full_path(image_path):
    if image_path:
        path = BASE_DIR / image_path
        if path.exists():
            return path
    return PLACEHOLDER_IMAGE


def save_product_image(source_path):
    source_path = Path(source_path)
    if not source_path.exists():
        raise RuntimeError("Выбранное изображение не найдено.")

    target_path = IMAGES_DIR / f"{uuid.uuid4().hex}.png"
    pixmap = QPixmap(str(source_path))
    if pixmap.isNull():
        raise RuntimeError("Не удалось открыть изображение.")

    scaled = pixmap.scaled(
        300,
        200,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    canvas = QPixmap(300, 200)
    canvas.fill(Qt.GlobalColor.white)
    painter = None
    try:
        from PyQt6.QtGui import QPainter

        painter = QPainter(canvas)
        x = (300 - scaled.width()) // 2
        y = (200 - scaled.height()) // 2
        painter.drawPixmap(x, y, scaled)
    finally:
        if painter:
            painter.end()

    if not canvas.save(str(target_path), "PNG"):
        shutil.copyfile(source_path, target_path)
    return relative_image_path(target_path)


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.user = None
        self.setWindowTitle("Вход")
        self.setMinimumWidth(320)

        self.login_input = QLineEdit()
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)

        login_button = QPushButton("Войти")
        login_button.clicked.connect(self.try_login)

        layout = QFormLayout(self)
        layout.addRow("Логин", self.login_input)
        layout.addRow("Пароль", self.password_input)
        layout.addRow(login_button)

    def try_login(self):
        try:
            user = authenticate_user(self.login_input.text().strip(), self.password_input.text())
            if not user:
                show_error(self, "Неверный логин или пароль.")
                return
            self.user = dict(user)
            self.accept()
        except Exception as error:
            show_error(self, str(error))


class ProductDialog(QDialog):
    def __init__(self, parent=None, product_id=None):
        super().__init__(parent)
        self.product_id = product_id
        self.saved_image_path = None
        self.selected_source_image = None
        self.setWindowTitle("Редактирование товара" if product_id else "Добавление товара")
        self.setMinimumWidth(520)

        self.type_combo = QComboBox()
        self.name_input = QLineEdit()
        self.composition_input = QTextEdit()
        self.price_input = QDoubleSpinBox()
        self.price_input.setRange(0, 10_000_000)
        self.price_input.setDecimals(2)
        self.price_input.setSuffix(" руб.")
        self.discount_input = QDoubleSpinBox()
        self.discount_input.setRange(0, 100)
        self.discount_input.setDecimals(2)
        self.discount_input.setSuffix(" %")
        self.image_label = QLabel("Изображение не выбрано")

        image_button = QPushButton("Выбрать изображение")
        image_button.clicked.connect(self.choose_image)
        save_button = QPushButton("Сохранить")
        save_button.clicked.connect(self.save_product)
        cancel_button = QPushButton("Отмена")
        cancel_button.clicked.connect(self.reject)

        buttons_layout = QHBoxLayout()
        buttons_layout.addWidget(save_button)
        buttons_layout.addWidget(cancel_button)

        layout = QFormLayout(self)
        layout.addRow("Тип", self.type_combo)
        layout.addRow("Название", self.name_input)
        layout.addRow("Состав", self.composition_input)
        layout.addRow("Стоимость", self.price_input)
        layout.addRow("Скидка", self.discount_input)
        layout.addRow(image_button, self.image_label)
        layout.addRow(buttons_layout)

        self.load_types()
        if product_id:
            self.load_product()

    def load_types(self):
        self.type_combo.clear()
        for product_type in get_product_types():
            self.type_combo.addItem(product_type["name"], product_type["id"])

    def load_product(self):
        product = get_product(self.product_id)
        if not product:
            show_error(self, "Товар не найден.")
            self.reject()
            return

        index = self.type_combo.findData(product["type_id"])
        self.type_combo.setCurrentIndex(max(index, 0))
        self.name_input.setText(product["name"])
        self.composition_input.setPlainText(product["composition"])
        self.price_input.setValue(product["price"])
        self.discount_input.setValue(product["discount"])
        self.saved_image_path = product["image_path"]
        self.image_label.setText(product["image_path"] or "Используется заглушка")

    def choose_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите изображение",
            str(BASE_DIR),
            "Изображения (*.png *.jpg *.jpeg *.bmp)",
        )
        if file_path:
            self.selected_source_image = file_path
            self.image_label.setText(Path(file_path).name)

    def save_product(self):
        try:
            name = self.name_input.text().strip()
            if not name:
                show_error(self, "Введите название товара.")
                return

            price = self.price_input.value()
            if price < 0:
                show_error(self, "Цена не может быть отрицательной.")
                return

            image_path = self.saved_image_path
            if self.selected_source_image:
                image_path = save_product_image(self.selected_source_image)
                if self.saved_image_path and self.saved_image_path != image_path:
                    delete_image_file(self.saved_image_path)

            values = (
                self.type_combo.currentData(),
                name,
                self.composition_input.toPlainText().strip(),
                price,
                self.discount_input.value(),
                image_path,
            )

            if self.product_id:
                update_product(self.product_id, *values)
            else:
                add_product(*values)
            self.accept()
        except Exception as error:
            show_error(self, str(error))


class CartDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.main_window = parent
        self.setWindowTitle("Корзина заказа")
        self.setMinimumSize(640, 420)

        self.cart_table = QTableWidget(0, 4)
        self.cart_table.setHorizontalHeaderLabels(["Товар", "Кол-во", "Цена", "Сумма"])
        self.cart_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.cart_table.verticalHeader().setVisible(False)
        self.cart_table.setAlternatingRowColors(True)
        self.cart_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.cart_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        self.customer_name_input = QLineEdit()
        self.customer_name_input.setPlaceholderText("Ваше имя для заказа")
        self.customer_name_input.setText(self.main_window.customer_name)
        self.customer_phone_input = QLineEdit()
        self.customer_phone_input.setPlaceholderText("Телефон для связи")
        self.customer_phone_input.setText(self.main_window.customer_phone)

        self.cart_total_label = QLabel("Итого: 0.00 руб.")
        self.cart_total_label.setObjectName("cartTotalLabel")

        self.remove_button = QPushButton("Убрать позицию")
        self.remove_button.clicked.connect(self.remove_selected_from_cart)
        self.clear_button = QPushButton("Очистить")
        self.clear_button.clicked.connect(self.clear_cart)
        self.checkout_button = QPushButton("Оформить заказ")
        self.checkout_button.setObjectName("primaryButton")
        self.checkout_button.clicked.connect(self.checkout_order)
        self.close_button = QPushButton("Закрыть")
        self.close_button.clicked.connect(self.accept)

        form_layout = QHBoxLayout()
        form_layout.addWidget(self.customer_name_input)
        form_layout.addWidget(self.customer_phone_input)
        form_layout.addWidget(self.cart_total_label)

        buttons_layout = QHBoxLayout()
        buttons_layout.addWidget(self.remove_button)
        buttons_layout.addWidget(self.clear_button)
        buttons_layout.addStretch()
        buttons_layout.addWidget(self.close_button)
        buttons_layout.addWidget(self.checkout_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self.cart_table)
        layout.addLayout(form_layout)
        layout.addLayout(buttons_layout)

        self.refresh_cart()

    def selected_cart_product_id(self):
        current_row = self.cart_table.currentRow()
        if current_row < 0:
            return None
        item = self.cart_table.item(current_row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def refresh_cart(self):
        self.cart_table.setRowCount(0)
        total = 0

        for product_id, item in self.main_window.cart.items():
            row = self.cart_table.rowCount()
            self.cart_table.insertRow(row)
            item_total = item["price"] * item["quantity"]
            total += item_total

            values = [
                QTableWidgetItem(item["name"]),
                QTableWidgetItem(str(item["quantity"])),
                QTableWidgetItem(f"{item['price']:.2f} руб."),
                QTableWidgetItem(f"{item_total:.2f} руб."),
            ]

            for column, table_item in enumerate(values):
                table_item.setData(Qt.ItemDataRole.UserRole, product_id)
                self.cart_table.setItem(row, column, table_item)

        self.cart_total_label.setText(f"Итого: {total:.2f} руб.")
        self.checkout_button.setEnabled(bool(self.main_window.cart))
        self.clear_button.setEnabled(bool(self.main_window.cart))
        self.remove_button.setEnabled(bool(self.main_window.cart))

    def remove_selected_from_cart(self):
        product_id = self.selected_cart_product_id()
        if not product_id:
            show_error(self, "Выберите позицию в корзине.")
            return

        self.main_window.cart[product_id]["quantity"] -= 1
        if self.main_window.cart[product_id]["quantity"] <= 0:
            del self.main_window.cart[product_id]
        self.main_window.refresh_cart_summary()
        self.refresh_cart()

    def clear_cart(self):
        self.main_window.cart.clear()
        self.main_window.refresh_cart_summary()
        self.refresh_cart()

    def checkout_order(self):
        if not self.main_window.cart:
            show_error(self, "Корзина пуста.")
            return

        customer_name = self.customer_name_input.text().strip()
        if not customer_name:
            show_error(self, "Введите имя для заказа.")
            return
        customer_phone = self.customer_phone_input.text().strip()
        if not customer_phone:
            show_error(self, "Введите телефон для связи.")
            return

        try:
            user_id = self.main_window.current_user["id"] if self.main_window.current_user else None
            order_items = [
                {
                    "product_id": product_id,
                    "quantity": item["quantity"],
                    "price": item["price"],
                }
                for product_id, item in self.main_window.cart.items()
            ]
            order_id = create_order(customer_name, customer_phone, user_id, order_items)
            self.main_window.cart.clear()
            self.main_window.refresh_cart_summary()
            self.refresh_cart()
            QMessageBox.information(
                self,
                "Заказ оформлен",
                f"Заказ №{order_id} создан. Менеджер увидит его в списке заказов.",
            )
            self.accept()
            self.main_window.customer_name = ""
            self.main_window.customer_phone = ""
        except Exception as error:
            show_error(self, str(error))

    def accept(self):
        self.main_window.customer_name = self.customer_name_input.text().strip()
        self.main_window.customer_phone = self.customer_phone_input.text().strip()
        super().accept()

    def reject(self):
        self.main_window.customer_name = self.customer_name_input.text().strip()
        self.main_window.customer_phone = self.customer_phone_input.text().strip()
        super().reject()


class OrdersDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.orders = []
        self.setWindowTitle("Заказы")
        self.setMinimumSize(900, 560)

        self.orders_table = QTableWidget(0, 6)
        self.orders_table.setHorizontalHeaderLabels(["№", "Дата", "Клиент", "Телефон", "Статус", "Сумма"])
        self.orders_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.orders_table.verticalHeader().setVisible(False)
        self.orders_table.setAlternatingRowColors(True)
        self.orders_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.orders_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.orders_table.itemSelectionChanged.connect(self.show_selected_order)

        self.items_table = QTableWidget(0, 4)
        self.items_table.setHorizontalHeaderLabels(["Товар", "Кол-во", "Цена", "Сумма"])
        self.items_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.items_table.verticalHeader().setVisible(False)
        self.items_table.setAlternatingRowColors(True)
        self.items_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        self.status_combo = QComboBox()
        for status_key, status_text in ORDER_STATUSES.items():
            self.status_combo.addItem(status_text, status_key)

        self.save_status_button = QPushButton("Сохранить статус")
        self.save_status_button.setObjectName("primaryButton")
        self.save_status_button.clicked.connect(self.save_status)
        self.refresh_button = QPushButton("Обновить")
        self.refresh_button.clicked.connect(self.load_orders)
        close_button = QPushButton("Закрыть")
        close_button.clicked.connect(self.accept)

        controls_layout = QHBoxLayout()
        controls_layout.addWidget(QLabel("Статус заказа"))
        controls_layout.addWidget(self.status_combo)
        controls_layout.addWidget(self.save_status_button)
        controls_layout.addStretch()
        controls_layout.addWidget(self.refresh_button)
        controls_layout.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self.orders_table)
        layout.addLayout(controls_layout)
        layout.addWidget(QLabel("Состав заказа"))
        layout.addWidget(self.items_table)

        self.load_orders()

    def load_orders(self):
        try:
            self.orders = [dict(order) for order in get_orders()]
            self.orders_table.setRowCount(0)
            self.items_table.setRowCount(0)

            for order in self.orders:
                row = self.orders_table.rowCount()
                self.orders_table.insertRow(row)
                values = [
                    str(order["id"]),
                    order["created_at"],
                    order["customer_name"],
                    order["customer_phone"],
                    ORDER_STATUSES.get(order["status"], order["status"]),
                    f"{order['total']:.2f} руб.",
                ]
                for column, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    item.setData(Qt.ItemDataRole.UserRole, order["id"])
                    self.orders_table.setItem(row, column, item)

            has_orders = bool(self.orders)
            self.status_combo.setEnabled(has_orders)
            self.save_status_button.setEnabled(has_orders)
            if has_orders:
                self.orders_table.selectRow(0)
        except Exception as error:
            show_error(self, str(error))

    def selected_order(self):
        current_row = self.orders_table.currentRow()
        if current_row < 0 or current_row >= len(self.orders):
            return None
        return self.orders[current_row]

    def show_selected_order(self):
        order = self.selected_order()
        self.items_table.setRowCount(0)
        if not order:
            return

        index = self.status_combo.findData(order["status"])
        self.status_combo.setCurrentIndex(max(index, 0))

        try:
            for order_item in get_order_items(order["id"]):
                row = self.items_table.rowCount()
                self.items_table.insertRow(row)
                values = [
                    order_item["product_name"],
                    str(order_item["quantity"]),
                    f"{order_item['price']:.2f} руб.",
                    f"{order_item['total']:.2f} руб.",
                ]
                for column, value in enumerate(values):
                    self.items_table.setItem(row, column, QTableWidgetItem(value))
        except Exception as error:
            show_error(self, str(error))

    def save_status(self):
        order = self.selected_order()
        if not order:
            show_error(self, "Выберите заказ.")
            return

        try:
            update_order_status(order["id"], self.status_combo.currentData())
            self.load_orders()
            QMessageBox.information(self, "Заказы", "Статус заказа обновлен.")
        except Exception as error:
            show_error(self, str(error))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_user = None
        self.cart = {}
        self.cart_dialog = None
        self.customer_name = ""
        self.customer_phone = ""
        self.orders_dialog = None
        self.product_dialog = None
        self.setWindowTitle(APP_TITLE)
        self.setMinimumSize(1000, 650)
        if ICON_IMAGE.exists():
            self.setWindowIcon(QIcon(str(ICON_IMAGE)))

        self.logo_label = QLabel()
        if LOGO_IMAGE.exists():
            self.logo_label.setPixmap(QPixmap(str(LOGO_IMAGE)).scaledToHeight(70))
        else:
            self.logo_label.setText(APP_TITLE)

        self.user_label = QLabel("Гость")
        self.user_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.login_button = QPushButton("Вход")
        self.login_button.clicked.connect(self.login)
        self.logout_button = QPushButton("Выход")
        self.logout_button.clicked.connect(self.logout)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Поиск")
        self.search_input.textChanged.connect(self.refresh_products)
        self.type_filter = QComboBox()
        self.type_filter.currentIndexChanged.connect(self.refresh_products)
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Цена по возрастанию", "asc")
        self.sort_combo.addItem("Цена по убыванию", "desc")
        self.sort_combo.currentIndexChanged.connect(self.refresh_products)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Фото", "Тип", "Название", "Состав", "Стоимость", "Скидка"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(90)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self.open_selected_product)

        self.add_button = QPushButton("Добавить")
        self.add_button.clicked.connect(lambda: self.open_product_dialog())
        self.edit_button = QPushButton("Редактировать")
        self.edit_button.clicked.connect(self.open_selected_product)
        self.delete_button = QPushButton("Удалить")
        self.delete_button.clicked.connect(self.delete_selected_product)
        self.orders_button = QPushButton("Просмотр заказов")
        self.orders_button.clicked.connect(self.show_orders)

        self.add_to_cart_button = QPushButton("В корзину")
        self.add_to_cart_button.clicked.connect(self.add_selected_to_cart)
        self.open_cart_button = QPushButton("Корзина (0)")
        self.open_cart_button.setObjectName("primaryButton")
        self.open_cart_button.clicked.connect(self.open_cart_dialog)

        self.tabs = QTabWidget()
        products_tab = QWidget()
        products_tab.setLayout(self.build_products_layout())
        self.tabs.addTab(products_tab, "Просмотр продукции")

        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)
        main_layout.addLayout(self.build_header_layout())
        main_layout.addWidget(self.tabs)
        self.setCentralWidget(central_widget)

        self.load_type_filter()
        self.apply_permissions()
        self.refresh_cart_summary()
        self.refresh_products()

    def build_header_layout(self):
        layout = QHBoxLayout()
        layout.addWidget(self.logo_label)
        layout.addStretch()
        layout.addWidget(self.user_label)
        layout.addWidget(self.login_button)
        layout.addWidget(self.logout_button)
        return layout

    def build_products_layout(self):
        layout = QVBoxLayout()
        filter_layout = QGridLayout()
        filter_layout.addWidget(self.search_input, 0, 0)
        filter_layout.addWidget(self.type_filter, 0, 1)
        filter_layout.addWidget(self.sort_combo, 0, 2)
        layout.addLayout(filter_layout)
        layout.addWidget(self.table)

        buttons_layout = QHBoxLayout()
        buttons_layout.addWidget(self.add_button)
        buttons_layout.addWidget(self.edit_button)
        buttons_layout.addWidget(self.delete_button)
        buttons_layout.addWidget(self.orders_button)
        buttons_layout.addStretch()
        buttons_layout.addWidget(self.add_to_cart_button)
        buttons_layout.addWidget(self.open_cart_button)
        layout.addLayout(buttons_layout)
        return layout

    def load_type_filter(self):
        current_data = self.type_filter.currentData()
        self.type_filter.blockSignals(True)
        self.type_filter.clear()
        self.type_filter.addItem("Все типы продукции", None)
        for product_type in get_product_types():
            self.type_filter.addItem(product_type["name"], product_type["id"])
        index = self.type_filter.findData(current_data)
        self.type_filter.setCurrentIndex(max(index, 0))
        self.type_filter.blockSignals(False)

    def refresh_products(self):
        try:
            products = get_products(
                self.search_input.text().strip(),
                self.type_filter.currentData(),
                self.sort_combo.currentData(),
            )
            self.table.setRowCount(0)
            for product in products:
                self.add_product_row(product)
        except Exception as error:
            show_error(self, str(error))

    def add_product_row(self, product):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setRowHeight(row, 90)

        image_item = QTableWidgetItem()
        image_item.setData(Qt.ItemDataRole.UserRole, product["id"])
        pixmap = QPixmap(str(image_full_path(product["image_path"]))).scaled(
            80,
            60,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        image_item.setData(Qt.ItemDataRole.DecorationRole, pixmap)

        values = [
            image_item,
            QTableWidgetItem(product["type_name"]),
            QTableWidgetItem(product["name"]),
            QTableWidgetItem(product["composition"]),
            QTableWidgetItem(f"{product['price']:.2f} руб."),
            QTableWidgetItem(f"{product['discount']:.2f} %"),
        ]

        highlight = QColor("#BB5FCA") if product["discount"] > 10 else None
        for column, item in enumerate(values):
            if column != 0:
                item.setData(Qt.ItemDataRole.UserRole, product["id"])
            if highlight:
                item.setBackground(highlight)
            self.table.setItem(row, column, item)

    def selected_product_id(self):
        current_row = self.table.currentRow()
        if current_row < 0:
            return None
        item = self.table.item(current_row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def login(self):
        dialog = LoginDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.current_user = dialog.user
            self.apply_permissions()

    def logout(self):
        self.current_user = None
        self.apply_permissions()

    def apply_permissions(self):
        role = self.current_user["role"] if self.current_user else "guest"
        full_name = self.current_user["full_name"] if self.current_user else "Гость"
        self.user_label.setText(full_name)
        self.login_button.setVisible(self.current_user is None)
        self.logout_button.setVisible(self.current_user is not None)
        self.add_button.setVisible(role in ("manager", "admin"))
        self.edit_button.setVisible(role in ("manager", "admin"))
        self.delete_button.setVisible(role == "admin")
        self.orders_button.setVisible(role in ("manager", "admin"))
        self.set_cart_visible(role in ("guest", "user"))

    def open_selected_product(self):
        product_id = self.selected_product_id()
        if not product_id:
            show_error(self, "Выберите товар.")
            return

        role = self.current_user["role"] if self.current_user else "guest"
        if role in ("manager", "admin"):
            self.open_product_dialog(product_id)
        else:
            self.show_product_details(product_id)

    def show_product_details(self, product_id):
        product = get_product(product_id)
        if not product:
            show_error(self, "Товар не найден.")
            return
        QMessageBox.information(
            self,
            "Подробности товара",
            (
                f"Название: {product['name']}\n"
                f"Состав: {product['composition']}\n"
                f"Стоимость: {product['price']:.2f} руб.\n"
                f"Скидка: {product['discount']:.2f} %"
            ),
        )

    def set_cart_visible(self, visible):
        self.add_to_cart_button.setVisible(visible)
        self.open_cart_button.setVisible(visible)
        if not visible and self.cart_dialog and self.cart_dialog.isVisible():
            self.cart_dialog.reject()

    def add_selected_to_cart(self):
        product_id = self.selected_product_id()
        if not product_id:
            show_error(self, "Выберите товар.")
            return

        product = get_product(product_id)
        if not product:
            show_error(self, "Товар не найден.")
            return

        final_price = product["price"] * (1 - product["discount"] / 100)
        if product_id not in self.cart:
            self.cart[product_id] = {
                "name": product["name"],
                "price": final_price,
                "quantity": 0,
            }
        self.cart[product_id]["quantity"] += 1
        self.refresh_cart_summary()

    def refresh_cart_summary(self):
        total_quantity = sum(item["quantity"] for item in self.cart.values())
        total_price = sum(item["price"] * item["quantity"] for item in self.cart.values())
        self.open_cart_button.setText(f"Корзина ({total_quantity}) - {total_price:.2f} руб.")
        if self.cart_dialog and self.cart_dialog.isVisible():
            self.cart_dialog.refresh_cart()

    def open_cart_dialog(self):
        if self.cart_dialog and self.cart_dialog.isVisible():
            self.cart_dialog.raise_()
            self.cart_dialog.activateWindow()
            return

        self.cart_dialog = CartDialog(self)
        self.cart_dialog.finished.connect(self.on_cart_dialog_closed)
        self.cart_dialog.show()

    def on_cart_dialog_closed(self, _result):
        self.cart_dialog = None

    def open_product_dialog(self, product_id=None):
        if self.product_dialog and self.product_dialog.isVisible():
            self.product_dialog.raise_()
            self.product_dialog.activateWindow()
            return

        self.product_dialog = ProductDialog(self, product_id)
        self.product_dialog.finished.connect(self.on_product_dialog_closed)
        self.product_dialog.show()

    def on_product_dialog_closed(self, result):
        self.product_dialog = None
        if result == QDialog.DialogCode.Accepted:
            self.load_type_filter()
            self.refresh_products()

    def delete_selected_product(self):
        product_id = self.selected_product_id()
        if not product_id:
            show_error(self, "Выберите товар.")
            return

        answer = QMessageBox.question(
            self,
            "Удаление товара",
            "Удалить выбранный товар?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            delete_product(product_id)
            self.refresh_products()
        except Exception as error:
            show_error(self, str(error))

    def show_orders(self):
        if self.orders_dialog and self.orders_dialog.isVisible():
            self.orders_dialog.raise_()
            self.orders_dialog.activateWindow()
            return

        self.orders_dialog = OrdersDialog(self)
        self.orders_dialog.finished.connect(self.on_orders_dialog_closed)
        self.orders_dialog.show()

    def on_orders_dialog_closed(self, _result):
        self.orders_dialog = None


def apply_style(app):
    app.setStyleSheet(
        """
        QWidget {
            font-family: "Comic Sans MS";
            font-size: 10pt;
            background-color: #F7FAFA;
            color: #1F2A33;
        }
        QLineEdit, QTextEdit, QComboBox, QDoubleSpinBox, QTableWidget {
            background-color: #FFFFFF;
            border: 1px solid #C8DADC;
            border-radius: 6px;
            padding: 6px;
            selection-background-color: #D7ECEC;
            selection-color: #1F2A33;
        }
        QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {
            border: 1px solid #6FA8AA;
        }
        QHeaderView::section {
            background-color: #DDEEEF;
            color: #24333D;
            font-weight: 600;
            padding: 7px;
            border: 1px solid #FFFFFF;
        }
        QTableWidget {
            gridline-color: #E3EEEE;
            alternate-background-color: #F2F7F7;
        }
        QTableWidget::item {
            padding: 4px;
        }
        QLabel#cartTotalLabel {
            color: #234A4D;
            font-weight: 700;
            padding: 0 8px;
        }
        QPushButton {
            background-color: #546F94;
            color: #FFFFFF;
            border: none;
            border-radius: 6px;
            padding: 8px 14px;
        }
        QPushButton:hover {
            background-color: #465D7D;
        }
        QPushButton#primaryButton {
            background-color: #2F7D73;
            font-weight: 600;
        }
        QPushButton#primaryButton:hover {
            background-color: #25695F;
        }
        QTabBar::tab {
            background-color: #DDEEEF;
            padding: 8px 16px;
            border-top-left-radius: 6px;
            border-top-right-radius: 6px;
            margin-right: 2px;
        }
        QTabBar::tab:selected {
            background-color: #FFFFFF;
            color: #234A4D;
            font-weight: 600;
        }
        """
    )


def prepare_database():
    initialize_database()
    if IMPORT_FILE.exists():
        try:
            import_excel_to_database(IMPORT_FILE)
        except Exception:
            pass
    seed_sample_products()


def main():
    prepare_database()
    app = QApplication(sys.argv)
    apply_style(app)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
