import os
import csv
import io
from functools import wraps
from datetime import date, datetime, timedelta

import mysql.connector
from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash


load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")

if not app.config["SECRET_KEY"]:
    raise RuntimeError("SECRET_KEY is missing from .env")


def get_db_connection():
    """Create a MySQL connection using values from the .env file."""
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
    )


def get_user_by_username(username):
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, username, password_hash, role "
                "FROM users WHERE username = %s",
                (username,),
            )
            return cursor.fetchone()
        finally:
            cursor.close()
    finally:
        connection.close()


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))

        if session.get("role") not in {"admin", "staff"}:
            session.clear()
            flash("Your account role is not valid.", "danger")
            return redirect(url_for("login"))

        return view(*args, **kwargs)

    return wrapped_view


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Only admin users can delete records.", "warning")
            return redirect(url_for("dashboard"))

        return view(*args, **kwargs)

    return wrapped_view


def get_suppliers():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, name, phone, email FROM suppliers "
                "ORDER BY name"
            )
            return cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()


def get_supplier(supplier_id):
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, name, phone, email FROM suppliers "
                "WHERE id = %s",
                (supplier_id,),
            )
            return cursor.fetchone()
        finally:
            cursor.close()
    finally:
        connection.close()


def get_products(search_term=""):
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            query = (
                "SELECT p.id, p.name, p.price, p.quantity, "
                "p.reorder_level, p.supplier_id, s.name AS supplier_name "
                "FROM products p "
                "LEFT JOIN suppliers s ON p.supplier_id = s.id "
            )
            params = ()
            if search_term:
                query += "WHERE p.name LIKE %s "
                params = (f"%{search_term}%",)
            query += "ORDER BY p.name"
            cursor.execute(query, params)
            return cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()


def get_product(product_id):
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, name, price, quantity, reorder_level, "
                "supplier_id FROM products WHERE id = %s",
                (product_id,),
            )
            return cursor.fetchone()
        finally:
            cursor.close()
    finally:
        connection.close()


def get_low_stock_products():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT id, name, quantity, reorder_level "
                "FROM products "
                "WHERE quantity <= reorder_level "
                "ORDER BY quantity, name"
            )
            return cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()


def get_transaction_history():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT t.id, t.type, t.quantity, t.created_at, "
                "p.name AS product_name, u.username "
                "FROM transactions t "
                "JOIN products p ON t.product_id = p.id "
                "LEFT JOIN users u ON t.user_id = u.id "
                "ORDER BY t.created_at DESC, t.id DESC"
            )
            return cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()


def get_dashboard_metrics():
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT COUNT(*) AS total_products, "
                "COALESCE(SUM(quantity), 0) AS total_stock "
                "FROM products"
            )
            metrics = cursor.fetchone()
            cursor.execute(
                "SELECT COUNT(*) AS low_stock_items "
                "FROM products WHERE quantity <= reorder_level"
            )
            metrics.update(cursor.fetchone())
            return metrics
        finally:
            cursor.close()
    finally:
        connection.close()


def get_stock_movement_chart():
    start_date = date.today() - timedelta(days=29)
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT DATE(created_at) AS movement_date, "
                "SUM(CASE WHEN type = 'IN' THEN quantity ELSE 0 END) "
                "AS stock_in, "
                "SUM(CASE WHEN type = 'OUT' THEN quantity ELSE 0 END) "
                "AS stock_out "
                "FROM transactions "
                "WHERE created_at >= %s "
                "GROUP BY DATE(created_at) "
                "ORDER BY movement_date",
                (datetime.combine(start_date, datetime.min.time()),),
            )
            rows = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()

    movement_by_date = {
        row["movement_date"]: {
            "stock_in": int(row["stock_in"]),
            "stock_out": int(row["stock_out"]),
        }
        for row in rows
    }
    labels = []
    stock_in = []
    stock_out = []

    for offset in range(30):
        current_date = start_date + timedelta(days=offset)
        movement = movement_by_date.get(current_date, {})
        labels.append(current_date.strftime("%d %b"))
        stock_in.append(movement.get("stock_in", 0))
        stock_out.append(movement.get("stock_out", 0))

    return {
        "labels": labels,
        "stock_in": stock_in,
        "stock_out": stock_out,
    }


def parse_report_dates(args):
    start_text = args.get("start_date", "").strip()
    end_text = args.get("end_date", "").strip()

    try:
        start_date = date.fromisoformat(start_text) if start_text else None
        end_date = date.fromisoformat(end_text) if end_text else None
    except ValueError:
        return None, None, "Choose valid start and end dates."

    if start_date and end_date and start_date > end_date:
        return None, None, "Start date cannot be after end date."

    return start_date, end_date, None


def get_report_rows(report_type, start_date=None, end_date=None):
    connection = get_db_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            if report_type == "stock":
                cursor.execute(
                    "SELECT id, name, quantity, reorder_level, price, "
                    "quantity * price AS estimated_stock_value "
                    "FROM products ORDER BY name"
                )
                return cursor.fetchall()

            transaction_type = "IN" if report_type == "purchase" else "OUT"
            query = (
                "SELECT p.id, p.name, p.price, "
                "SUM(t.quantity) AS quantity, "
                "SUM(t.quantity * p.price) AS estimated_value "
                "FROM transactions t "
                "JOIN products p ON t.product_id = p.id "
                "WHERE t.type = %s"
            )
            params = [transaction_type]

            if start_date:
                query += " AND t.created_at >= %s"
                params.append(datetime.combine(start_date, datetime.min.time()))
            if end_date:
                query += " AND t.created_at < %s"
                params.append(
                    datetime.combine(
                        end_date + timedelta(days=1),
                        datetime.min.time(),
                    )
                )

            query += " GROUP BY p.id, p.name, p.price ORDER BY p.name"
            cursor.execute(query, tuple(params))
            return cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()


def make_csv_response(report_type, rows):
    output = io.StringIO()
    writer = csv.writer(output)

    if report_type == "stock":
        writer.writerow(
            [
                "Product",
                "Quantity",
                "Reorder Level",
                "Current Unit Price",
                "Estimated Stock Value",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    row["name"],
                    row["quantity"],
                    row["reorder_level"],
                    row["price"],
                    row["estimated_stock_value"],
                ]
            )
    else:
        summary_name = (
            "Purchase" if report_type == "purchase" else "Sales"
        )
        writer.writerow(
            [
                "Product",
                "Quantity",
                "Current Unit Price",
                f"Estimated {summary_name} Value",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    row["name"],
                    row["quantity"],
                    row["price"],
                    row["estimated_value"],
                ]
            )

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": (
                f"attachment; filename={report_type}_report.csv"
            )
        },
    )


def validate_supplier(form):
    name = form.get("name", "").strip()
    phone = form.get("phone", "").strip() or None
    email = form.get("email", "").strip() or None

    if not name:
        return None, "Supplier name is required."
    if len(name) > 100:
        return None, "Supplier name cannot exceed 100 characters."
    if phone and len(phone) > 20:
        return None, "Phone number cannot exceed 20 characters."
    if email and len(email) > 100:
        return None, "Email cannot exceed 100 characters."

    return {"name": name, "phone": phone, "email": email}, None


def validate_product(form):
    name = form.get("name", "").strip()
    price_text = form.get("price", "").strip()
    reorder_text = form.get("reorder_level", "").strip()
    supplier_text = form.get("supplier_id", "").strip()

    if not name:
        return None, "Product name is required."
    if len(name) > 100:
        return None, "Product name cannot exceed 100 characters."

    try:
        price = float(price_text)
        reorder_level = int(reorder_text)
    except (TypeError, ValueError):
        return None, "Enter a valid price and reorder level."

    if price < 0:
        return None, "Price cannot be negative."
    if reorder_level < 0:
        return None, "Reorder level cannot be negative."

    try:
        supplier_id = int(supplier_text) if supplier_text else None
    except ValueError:
        return None, "Choose a valid supplier."
    return {
        "name": name,
        "price": price,
        "reorder_level": reorder_level,
        "supplier_id": supplier_id,
    }, None


def validate_stock_movement(form):
    product_text = form.get("product_id", "").strip()
    movement_type = form.get("type", "").strip().upper()
    quantity_text = form.get("quantity", "").strip()

    try:
        product_id = int(product_text)
    except (TypeError, ValueError):
        return None, "Choose a valid product."

    if movement_type not in {"IN", "OUT"}:
        return None, "Choose Stock In or Stock Out."

    try:
        quantity = int(quantity_text)
    except (TypeError, ValueError):
        return None, "Enter a whole number greater than 0."

    if quantity <= 0:
        return None, "Quantity must be greater than 0."

    return {
        "product_id": product_id,
        "type": movement_type,
        "quantity": quantity,
    }, None


@app.route("/")
def home():
    return render_template("index.html", active_page="home")


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Enter both username and password.", "danger")
        else:
            try:
                user = get_user_by_username(username)
            except mysql.connector.Error:
                app.logger.exception("Database error while logging in")
                flash("Unable to connect to the database.", "danger")
            else:
                if user and check_password_hash(
                    user["password_hash"], password
                ):
                    session.clear()
                    session["user_id"] = user["id"]
                    session["username"] = user["username"]
                    session["role"] = user["role"]
                    return redirect(url_for("dashboard"))

                flash("Invalid username or password.", "danger")

    return render_template("login.html")


@app.route("/dashboard")
@login_required
def dashboard():
    try:
        low_stock_products = get_low_stock_products()
        dashboard_metrics = get_dashboard_metrics()
        movement_chart = get_stock_movement_chart()
    except mysql.connector.Error:
        app.logger.exception("Unable to load dashboard reports")
        flash("Unable to load dashboard reports.", "danger")
        low_stock_products = []
        dashboard_metrics = {
            "total_products": 0,
            "total_stock": 0,
            "low_stock_items": 0,
        }
        movement_chart = {
            "labels": [],
            "stock_in": [],
            "stock_out": [],
        }

    return render_template(
        "dashboard.html",
        username=session["username"],
        role=session["role"],
        low_stock_products=low_stock_products,
        dashboard_metrics=dashboard_metrics,
        movement_chart=movement_chart,
        active_page="dashboard",
    )


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/suppliers")
@login_required
def suppliers():
    try:
        suppliers_list = get_suppliers()
    except mysql.connector.Error:
        app.logger.exception("Unable to load suppliers")
        flash("Unable to load suppliers from the database.", "danger")
        suppliers_list = []

    return render_template(
        "suppliers/list.html",
        suppliers=suppliers_list,
        active_page="suppliers",
    )


@app.route("/suppliers/add", methods=["GET", "POST"])
@login_required
def add_supplier():
    form_data = {}
    if request.method == "POST":
        form_data = request.form
        values, error = validate_supplier(form_data)
        if error:
            flash(error, "danger")
        else:
            try:
                connection = get_db_connection()
                try:
                    cursor = connection.cursor()
                    try:
                        cursor.execute(
                            "INSERT INTO suppliers (name, phone, email) "
                            "VALUES (%s, %s, %s)",
                            (
                                values["name"],
                                values["phone"],
                                values["email"],
                            ),
                        )
                        connection.commit()
                    finally:
                        cursor.close()
                finally:
                    connection.close()
            except mysql.connector.Error:
                app.logger.exception("Unable to add supplier")
                flash("Unable to add the supplier.", "danger")
            else:
                flash("Supplier added successfully.", "success")
                return redirect(url_for("suppliers"))

    return render_template(
        "suppliers/form.html",
        form_data=form_data,
        title="Add Supplier",
        active_page="suppliers",
    )


@app.route("/suppliers/<int:supplier_id>/edit", methods=["GET", "POST"])
@login_required
def edit_supplier(supplier_id):
    try:
        supplier = get_supplier(supplier_id)
    except mysql.connector.Error:
        app.logger.exception("Unable to load supplier")
        flash("Unable to load the supplier.", "danger")
        return redirect(url_for("suppliers"))

    if not supplier:
        flash("Supplier not found.", "warning")
        return redirect(url_for("suppliers"))

    form_data = supplier
    if request.method == "POST":
        form_data = request.form
        values, error = validate_supplier(form_data)
        if error:
            flash(error, "danger")
        else:
            try:
                connection = get_db_connection()
                try:
                    cursor = connection.cursor()
                    try:
                        cursor.execute(
                            "UPDATE suppliers SET name = %s, phone = %s, "
                            "email = %s WHERE id = %s",
                            (
                                values["name"],
                                values["phone"],
                                values["email"],
                                supplier_id,
                            ),
                        )
                        connection.commit()
                    finally:
                        cursor.close()
                finally:
                    connection.close()
            except mysql.connector.Error:
                app.logger.exception("Unable to edit supplier")
                flash("Unable to update the supplier.", "danger")
            else:
                flash("Supplier updated successfully.", "success")
                return redirect(url_for("suppliers"))

    return render_template(
        "suppliers/form.html",
        form_data=form_data,
        title="Edit Supplier",
        active_page="suppliers",
    )


@app.route("/suppliers/<int:supplier_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete_supplier(supplier_id):
    try:
        connection = get_db_connection()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "DELETE FROM suppliers WHERE id = %s",
                    (supplier_id,),
                )
                connection.commit()
            finally:
                cursor.close()
        finally:
            connection.close()
    except mysql.connector.IntegrityError:
        flash(
            "This supplier is in use by a product and cannot be deleted.",
            "warning",
        )
    except mysql.connector.Error:
        app.logger.exception("Unable to delete supplier")
        flash("Unable to delete the supplier.", "danger")
    else:
        flash("Supplier deleted successfully.", "success")

    return redirect(url_for("suppliers"))


@app.route("/products")
@login_required
def products():
    search_term = request.args.get("q", "").strip()
    try:
        products_list = get_products(search_term)
    except mysql.connector.Error:
        app.logger.exception("Unable to load products")
        flash("Unable to load products from the database.", "danger")
        products_list = []

    return render_template(
        "products/list.html",
        products=products_list,
        search_term=search_term,
        active_page="products",
    )


@app.route("/products/add", methods=["GET", "POST"])
@login_required
def add_product():
    form_data = {}
    try:
        suppliers_list = get_suppliers()
    except mysql.connector.Error:
        app.logger.exception("Unable to load suppliers")
        flash("Unable to load suppliers.", "danger")
        suppliers_list = []

    if request.method == "POST":
        form_data = request.form
        values, error = validate_product(form_data)
        if error:
            flash(error, "danger")
        else:
            try:
                connection = get_db_connection()
                try:
                    cursor = connection.cursor()
                    try:
                        cursor.execute(
                            "INSERT INTO products "
                            "(name, price, quantity, reorder_level, supplier_id) "
                            "VALUES (%s, %s, 0, %s, %s)",
                            (
                                values["name"],
                                values["price"],
                                values["reorder_level"],
                                values["supplier_id"],
                            ),
                        )
                        connection.commit()
                    finally:
                        cursor.close()
                finally:
                    connection.close()
            except mysql.connector.Error:
                app.logger.exception("Unable to add product")
                flash("Unable to add the product.", "danger")
            else:
                flash("Product added successfully.", "success")
                return redirect(url_for("products"))

    return render_template(
        "products/form.html",
        form_data=form_data,
        suppliers=suppliers_list,
        title="Add Product",
        active_page="products",
    )


@app.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def edit_product(product_id):
    try:
        product = get_product(product_id)
        suppliers_list = get_suppliers()
    except mysql.connector.Error:
        app.logger.exception("Unable to load product")
        flash("Unable to load the product.", "danger")
        return redirect(url_for("products"))

    if not product:
        flash("Product not found.", "warning")
        return redirect(url_for("products"))

    form_data = product
    if request.method == "POST":
        form_data = request.form
        values, error = validate_product(form_data)
        if error:
            flash(error, "danger")
        else:
            try:
                connection = get_db_connection()
                try:
                    cursor = connection.cursor()
                    try:
                        cursor.execute(
                            "UPDATE products SET name = %s, price = %s, "
                            "reorder_level = %s, supplier_id = %s "
                            "WHERE id = %s",
                            (
                                values["name"],
                                values["price"],
                                values["reorder_level"],
                                values["supplier_id"],
                                product_id,
                            ),
                        )
                        connection.commit()
                    finally:
                        cursor.close()
                finally:
                    connection.close()
            except mysql.connector.Error:
                app.logger.exception("Unable to edit product")
                flash("Unable to update the product.", "danger")
            else:
                flash("Product updated successfully.", "success")
                return redirect(url_for("products"))

    return render_template(
        "products/form.html",
        form_data=form_data,
        suppliers=suppliers_list,
        title="Edit Product",
        active_page="products",
    )


@app.route("/products/<int:product_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete_product(product_id):
    try:
        connection = get_db_connection()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "DELETE FROM products WHERE id = %s",
                    (product_id,),
                )
                connection.commit()
            finally:
                cursor.close()
        finally:
            connection.close()
    except mysql.connector.IntegrityError:
        flash(
            "This product is in use by a transaction and cannot be deleted.",
            "warning",
        )
    except mysql.connector.Error:
        app.logger.exception("Unable to delete product")
        flash("Unable to delete the product.", "danger")
    else:
        flash("Product deleted successfully.", "success")

    return redirect(url_for("products"))


@app.route("/stock", methods=["GET", "POST"])
@login_required
def stock():
    form_data = {}
    try:
        products_list = get_products()
    except mysql.connector.Error:
        app.logger.exception("Unable to load products for stock")
        flash("Unable to load products.", "danger")
        products_list = []

    if request.method == "POST":
        form_data = request.form
        values, error = validate_stock_movement(form_data)
        if error:
            flash(error, "danger")
        else:
            connection = None
            cursor = None
            try:
                connection = get_db_connection()
                cursor = connection.cursor(dictionary=True)
                cursor.execute(
                    "SELECT id, name, quantity FROM products "
                    "WHERE id = %s FOR UPDATE",
                    (values["product_id"],),
                )
                product = cursor.fetchone()

                if not product:
                    flash("Product not found.", "warning")
                else:
                    if values["type"] == "IN":
                        new_quantity = (
                            product["quantity"] + values["quantity"]
                        )
                    else:
                        new_quantity = (
                            product["quantity"] - values["quantity"]
                        )

                    if new_quantity < 0:
                        flash(
                            "Not enough stock. "
                            f"{product['name']} has only "
                            f"{product['quantity']} units.",
                            "warning",
                        )
                    else:
                        cursor.execute(
                            "UPDATE products SET quantity = %s "
                            "WHERE id = %s",
                            (new_quantity, values["product_id"]),
                        )
                        cursor.execute(
                            "INSERT INTO transactions "
                            "(product_id, user_id, type, quantity) "
                            "VALUES (%s, %s, %s, %s)",
                            (
                                values["product_id"],
                                session["user_id"],
                                values["type"],
                                values["quantity"],
                            ),
                        )
                        connection.commit()
                        flash(
                            f"Stock {values['type']} recorded for "
                            f"{product['name']}.",
                            "success",
                        )
                        return redirect(url_for("stock"))
            except mysql.connector.Error:
                if connection:
                    connection.rollback()
                app.logger.exception("Unable to record stock movement")
                flash("Unable to record the stock movement.", "danger")
            finally:
                if cursor:
                    cursor.close()
                if connection:
                    connection.close()

    try:
        transactions = get_transaction_history()
    except mysql.connector.Error:
        app.logger.exception("Unable to load transaction history")
        flash("Unable to load transaction history.", "danger")
        transactions = []

    return render_template(
        "stock.html",
        products=products_list,
        transactions=transactions,
        form_data=form_data,
        active_page="stock",
    )


@app.route("/reports")
@login_required
def reports():
    start_date, end_date, date_error = parse_report_dates(request.args)
    if date_error:
        flash(date_error, "danger")

    try:
        stock_summary = get_report_rows("stock")
        purchase_summary = get_report_rows(
            "purchase", start_date, end_date
        )
        sales_summary = get_report_rows("sales", start_date, end_date)
    except mysql.connector.Error:
        app.logger.exception("Unable to load reports")
        flash("Unable to load reports from the database.", "danger")
        stock_summary = []
        purchase_summary = []
        sales_summary = []

    return render_template(
        "reports.html",
        stock_summary=stock_summary,
        purchase_summary=purchase_summary,
        sales_summary=sales_summary,
        start_date=start_date.isoformat() if start_date else "",
        end_date=end_date.isoformat() if end_date else "",
        active_page="reports",
    )


@app.route("/reports/export/<report_type>")
@login_required
def export_report(report_type):
    if report_type not in {"stock", "purchase", "sales"}:
        flash("Unknown report.", "warning")
        return redirect(url_for("reports"))

    start_date, end_date, date_error = parse_report_dates(request.args)
    if date_error:
        flash(date_error, "danger")
        return redirect(url_for("reports"))

    try:
        rows = get_report_rows(report_type, start_date, end_date)
    except mysql.connector.Error:
        app.logger.exception("Unable to export report")
        flash("Unable to export the report.", "danger")
        return redirect(url_for("reports"))

    return make_csv_response(report_type, rows)


if __name__ == "__main__":
    app.run(debug=True)
