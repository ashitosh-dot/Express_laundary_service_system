
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_bcrypt import Bcrypt
import pymysql
pymysql.install_as_MySQLdb()
import MySQLdb
import config
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your_secret_key'  # Replace with a secure key
bcrypt = Bcrypt(app)

# Database connection
def get_db():
    return MySQLdb.connect(
        host=config.DB_HOST,
        user=config.DB_USER,
        passwd=config.DB_PASSWORD,
        db=config.DB_NAME
    )

@app.route('/')
def landing():
    # New landing page route
    return render_template('landing.html')

@app.route('/home')
def home():
    return redirect(url_for('login'))

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
        
        conn = get_db()
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                           (name, email, hashed_pw))
            conn.commit()
            flash("Signup successful! Please login.", "success")
            return redirect(url_for('login'))
        except MySQLdb.IntegrityError:
            flash("Email already exists!", "danger")
        finally:
            cursor.close()
            conn.close()
    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if user and bcrypt.check_password_hash(user[3], password):
            session['user_id'] = user[0]
            session['name'] = user[1]
            flash("Login successful!", "success")
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid credentials", "danger")
    return render_template('login.html')

@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        admin_id = request.form.get('admin_id')
        admin_password = request.form.get('admin_password')
        
        if admin_id == 'EXL-ADMIN5461' and admin_password == 'EXL@admin5461':
            session['admin_logged_in'] = True
            flash("Admin login successful!", "success")
            return redirect(url_for('admin_dashboard'))
        else:
            flash("Invalid admin credentials", "danger")
            
    return render_template('Alogin.html')  # Admin login template

@app.route('/admin_dashboard')
def admin_dashboard():
    # Check if admin is logged in
    if not session.get('admin_logged_in'):
        flash("Please login as admin to access dashboard", "warning")
        return redirect(url_for('admin_login'))
    
    return render_template('admin.html')

@app.route('/admin_users')
def admin_users():
    # Check if admin is logged in
    if not session.get('admin_logged_in'):
        flash("Please login as admin to access users page", "warning")
        return redirect(url_for('admin_login'))
    
    return render_template('admin_users.html')  # You'll need to create this template

@app.route('/admin_queries')
def admin_queries():
    # Check if admin is logged in
    if not session.get('admin_logged_in'):
        flash("Please login as admin to access queries page", "warning")
        return redirect(url_for('admin_login'))
    
    return render_template('admin_queries.html')  # You'll need to create this template

@app.route('/api/admin/orders')
def admin_get_orders():
    # Check if admin is logged in
    if not session.get('admin_logged_in'):
        return jsonify({"error": "Unauthorized"}), 401
    
    conn = get_db()
    cursor = conn.cursor(MySQLdb.cursors.DictCursor)
    
    try:
        # Fetch all orders from all users, joining with user info
        cursor.execute("""
            SELECT o.*, u.name as customer_name, u.email as customer_email, 
                   ca.address, ca.delivery_time 
            FROM orders o
            JOIN users u ON o.customer_id = u.id
            LEFT JOIN customer_addresses ca ON o.order_id = ca.order_id
            ORDER BY o.date_time DESC
        """)
        
        orders = cursor.fetchall()
        
        # Convert date_time to string format for JSON serialization
        for order in orders:
            if 'date_time' in order and order['date_time']:
                order['date_time'] = order['date_time'].strftime('%Y-%m-%d %H:%M:%S')
        
        # Fetch items for each order
        for order in orders:
            cursor.execute("""
                SELECT * FROM order_items
                WHERE order_id = %s
            """, (order['order_id'],))
            
            order['items'] = cursor.fetchall()
            
            # Get order status
            cursor.execute("""
                SELECT status, reason FROM order_status 
                WHERE order_id = %s
            """, (order['order_id'],))
            
            status_info = cursor.fetchone()
            if status_info:
                order['status'] = status_info['status']
                order['reason'] = status_info['reason']
            else:
                order['status'] = None
                order['reason'] = None
        
        return jsonify({"orders": orders})
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/update_order_status', methods=['POST'])
def update_order_status():
    # Check if admin is logged in
    if not session.get('admin_logged_in'):
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.json
    order_id = data.get('order_id')
    status = data.get('status')  # 'approved' or 'disapproved'
    reason = data.get('reason', '')  # Reason for disapproval if applicable
    
    if not order_id or not status:
        return jsonify({"error": "Missing required fields"}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        # First, check if the order status table exists, if not create it
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_status (
                id INT AUTO_INCREMENT PRIMARY KEY,
                order_id INT,
                status VARCHAR(20) NOT NULL,
                reason TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id) REFERENCES orders(order_id)
            )
        """)
        
        # Check if status record already exists
        cursor.execute("SELECT id FROM order_status WHERE order_id = %s", (order_id,))
        status_record = cursor.fetchone()
        
        if status_record:
            # Update existing record
            cursor.execute("""
                UPDATE order_status 
                SET status = %s, reason = %s, updated_at = NOW()
                WHERE order_id = %s
            """, (status, reason, order_id))
        else:
            # Insert new record
            cursor.execute("""
                INSERT INTO order_status (order_id, status, reason)
                VALUES (%s, %s, %s)
            """, (order_id, status, reason))
            
        # If order is approved, create progress tracking record
        if status == 'approved':
            # Create order_progress table if it doesn't exist
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS order_progress (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    order_id INT UNIQUE,
                    picked BOOLEAN DEFAULT FALSE,
                    service_completed BOOLEAN DEFAULT FALSE,
                    ready_for_return BOOLEAN DEFAULT FALSE,
                    payment_collected BOOLEAN DEFAULT FALSE,
                    returned BOOLEAN DEFAULT FALSE,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (order_id) REFERENCES orders(order_id)
                )
            """)
            
            # Check if progress record already exists
            cursor.execute("SELECT id FROM order_progress WHERE order_id = %s", (order_id,))
            progress_record = cursor.fetchone()
            
            if not progress_record:
                # Insert new progress record with default values
                cursor.execute("""
                    INSERT INTO order_progress (order_id)
                    VALUES (%s)
                """, (order_id,))
        
        conn.commit()
        return jsonify({"success": True, "message": f"Order {status} successfully"})
    
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/get_order_progress', methods=['GET'])
def get_order_progress():
    # Check if admin is logged in
    if not session.get('admin_logged_in'):
        return jsonify({"error": "Unauthorized"}), 401
    
    order_id = request.args.get('order_id')
    
    if not order_id:
        return jsonify({"error": "Missing order_id parameter"}), 400
    
    conn = get_db()
    cursor = conn.cursor(MySQLdb.cursors.DictCursor)
    
    try:
        # Create order_progress table if it doesn't exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_progress (
                id INT AUTO_INCREMENT PRIMARY KEY,
                order_id INT UNIQUE,
                picked BOOLEAN DEFAULT FALSE,
                service_completed BOOLEAN DEFAULT FALSE,
                ready_for_return BOOLEAN DEFAULT FALSE,
                payment_collected BOOLEAN DEFAULT FALSE,
                returned BOOLEAN DEFAULT FALSE,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id) REFERENCES orders(order_id)
            )
        """)
        
        # Check if progress record exists
        cursor.execute("""
            SELECT * FROM order_progress WHERE order_id = %s
        """, (order_id,))
        
        progress = cursor.fetchone()
        
        if not progress:
            # Insert new progress record with default values
            cursor.execute("""
                INSERT INTO order_progress (order_id)
                VALUES (%s)
            """, (order_id,))
            conn.commit()
            
            # Fetch the newly created record
            cursor.execute("""
                SELECT * FROM order_progress WHERE order_id = %s
            """, (order_id,))
            progress = cursor.fetchone()
        
        return jsonify({"progress": progress})
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/update_order_progress', methods=['POST'])
def update_order_progress():
    # Check if admin is logged in
    if not session.get('admin_logged_in'):
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.json
    order_id = data.get('order_id')
    progress_status = data.get('progress_status')
    value = data.get('value', True)  # Default to True for setting progress
    
    if not order_id or not progress_status:
        return jsonify({"error": "Missing required fields"}), 400
    
    # Validate progress_status
    valid_statuses = ['picked', 'service_completed', 'ready_for_return', 'payment_collected', 'returned']
    if progress_status not in valid_statuses:
        return jsonify({"error": f"Invalid progress status. Must be one of: {', '.join(valid_statuses)}"}), 400
    
    conn = get_db()
    cursor = conn.cursor(MySQLdb.cursors.DictCursor)
    
    try:
        # Create order_progress table if it doesn't exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_progress (
                id INT AUTO_INCREMENT PRIMARY KEY,
                order_id INT UNIQUE,
                picked BOOLEAN DEFAULT FALSE,
                service_completed BOOLEAN DEFAULT FALSE,
                ready_for_return BOOLEAN DEFAULT FALSE,
                payment_collected BOOLEAN DEFAULT FALSE,
                returned BOOLEAN DEFAULT FALSE,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id) REFERENCES orders(order_id)
            )
        """)
        
        # Check if progress record exists
        cursor.execute("""
            SELECT * FROM order_progress WHERE order_id = %s
        """, (order_id,))
        
        progress = cursor.fetchone()
        
        if not progress:
            # Insert new progress record with the specified status set to value
            fields = ['order_id', progress_status]
            values = [order_id, value]
            
            placeholders = ', '.join(['%s'] * len(fields))
            columns = ', '.join(fields)
            
            cursor.execute(f"""
                INSERT INTO order_progress ({columns})
                VALUES ({placeholders})
            """, values)
        else:
            # Update existing record
            cursor.execute(f"""
                UPDATE order_progress 
                SET {progress_status} = %s, updated_at = NOW()
                WHERE order_id = %s
            """, (value, order_id))
        
        # If status is payment_collected and value is True, update the payment status in orders table
        if progress_status == 'payment_collected' and value:
            cursor.execute("""
                UPDATE orders SET payment_status = 'Completed'
                WHERE order_id = %s AND payment_status = 'Pending'
            """, (order_id,))
        
        conn.commit()
        
        # Fetch updated progress record
        cursor.execute("""
            SELECT * FROM order_progress WHERE order_id = %s
        """, (order_id,))
        updated_progress = cursor.fetchone()
        
        return jsonify({
            "success": True, 
            "message": f"Order progress updated successfully",
            "progress": updated_progress
        })
    
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/get_users')
def admin_get_users():
    # Check if admin is logged in
    if not session.get('admin_logged_in'):
        return jsonify({"error": "Unauthorized"}), 401
    
    conn = get_db()
    cursor = conn.cursor(MySQLdb.cursors.DictCursor)
    
    try:
        cursor.execute("SELECT id, name, email, created_at FROM users ORDER BY created_at DESC")
        users = cursor.fetchall()
        
        # Convert date_time to string format for JSON serialization
        for user in users:
            if 'created_at' in user and user['created_at']:
                user['created_at'] = user['created_at'].strftime('%Y-%m-%d %H:%M:%S')
                
        return jsonify({"users": users})
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    finally:
        cursor.close()
        conn.close()

@app.route('/api/admin/get_queries')
def admin_get_queries():
    # Check if admin is logged in
    if not session.get('admin_logged_in'):
        return jsonify({"error": "Unauthorized"}), 401
    
    conn = get_db()
    cursor = conn.cursor(MySQLdb.cursors.DictCursor)
    
    try:
        cursor.execute("SELECT * FROM queries ORDER BY created_at DESC")
        queries = cursor.fetchall()
        
        # Convert date_time to string format for JSON serialization
        for query in queries:
            if 'created_at' in query and query['created_at']:
                query['created_at'] = query['created_at'].strftime('%Y-%m-%d %H:%M:%S')
                
        return jsonify({"queries": queries})
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    finally:
        cursor.close()
        conn.close()

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        flash("Please login to access dashboard", "warning")
        return redirect(url_for('login'))
    return render_template('dashboard.html', name=session['name'])

@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully", "info")
    return redirect(url_for('landing'))  # Redirect to landing page instead of login

@app.route('/admin_logout')
def admin_logout():
    if 'admin_logged_in' in session:
        session.pop('admin_logged_in')
    flash("Admin logged out successfully", "info")
    return redirect(url_for('landing'))

@app.route('/aboutus')
def aboutus():
    return render_template('aboutus.html')

@app.route('/placeorder', methods=['GET', 'POST'])
def placeorder():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    name = session['name']  # Get the logged-in user's name
    customer_id = session['user_id']
    
    if request.method == 'POST':
        # Get form data
        address = request.form['address']
        service_type = request.form['service']
        delivery_time = request.form['estimation']
        payment_mode = request.form['paymentMethod']
        
        # Initialize variables for order details
        total_amount = 0
        total_clothes = 0
        order_items = []
        
        # List of all possible laundry items
        all_items = [
            "T-Shirt", "Shirt", "Jeans", "Trouser", "Jacket", "Sweater", "Socks", "Shorts",
            "Kurti", "Saree", "Leggings", "Top", "Dress", "Blouse", "Coat", "Handbag",
            "Blanket", "Bedsheet", "Curtain", "Pillow Cover"
        ]
        
        # Process each item in the order
        for item in all_items:
            if item in request.form and request.form[item].isdigit():
                quantity = int(request.form[item])
                if quantity > 0:
                    # Get price based on service type (you may need to adjust this based on your pricing model)
                    # For now, we'll use a simple pricing model
                    price_mapping = {
                        "Wash": {
                            "T-Shirt": 30, "Shirt": 35, "Jeans": 45, "Trouser": 40,
                            "Jacket": 60, "Sweater": 55, "Socks": 10, "Shorts": 25,
                            "Kurti": 30, "Saree": 55, "Leggings": 20, "Top": 25,
                            "Dress": 40, "Blouse": 35, "Coat": 60, "Handbag": 45,
                            "Blanket": 100, "Bedsheet": 60, "Curtain": 70, "Pillow Cover": 15
                        },
                        "Iron": {
                            "T-Shirt": 15, "Shirt": 20, "Jeans": 25, "Trouser": 20,
                            "Jacket": 30, "Sweater": 25, "Socks": 5, "Shorts": 10,
                            "Kurti": 15, "Saree": 30, "Leggings": 10, "Top": 15,
                            "Dress": 20, "Blouse": 15, "Coat": 30, "Handbag": 20,
                            "Blanket": 50, "Bedsheet": 30, "Curtain": 35, "Pillow Cover": 10
                        },
                        "Wash & Iron": {
                            "T-Shirt": 40, "Shirt": 50, "Jeans": 60, "Trouser": 55,
                            "Jacket": 75, "Sweater": 70, "Socks": 12, "Shorts": 30,
                            "Kurti": 40, "Saree": 75, "Leggings": 30, "Top": 35,
                            "Dress": 60, "Blouse": 45, "Coat": 75, "Handbag": 60,
                            "Blanket": 140, "Bedsheet": 90, "Curtain": 95, "Pillow Cover": 20
                        }
                    }
                    
                    price = price_mapping[service_type][item]
                    item_total = price * quantity
                    total_amount += item_total
                    total_clothes += quantity
                    
                    order_items.append({
                        'item_name': item,
                        'quantity': quantity,
                        'price': price,
                        'item_total': item_total
                    })
        
        # Default payment status based on payment mode
        payment_status = "Completed" if payment_mode == "Online" else "Pending"
        
        # Create database connection
        conn = get_db()
        cursor = conn.cursor()
        
        try:
            # Insert order into orders table
            cursor.execute("""
                INSERT INTO orders (customer_id, total_amount, total_clothes, payment_status, payment_mode, date_time) 
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (customer_id, total_amount, total_clothes, payment_status, payment_mode, datetime.now()))
            
            # Get the order ID of the newly inserted order
            order_id = cursor.lastrowid
            
            # Create order details table if it doesn't exist
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS order_items (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    order_id INT,
                    item_name VARCHAR(50),
                    quantity INT,
                    price DECIMAL(10,2),
                    item_total DECIMAL(10,2),
                    FOREIGN KEY (order_id) REFERENCES orders(order_id)
                )
            """)
            
            # Insert order items
            for item in order_items:
                cursor.execute("""
                    INSERT INTO order_items (order_id, item_name, quantity, price, item_total)
                    VALUES (%s, %s, %s, %s, %s)
                """, (order_id, item['item_name'], item['quantity'], item['price'], item['item_total']))
            
            # Create customer_addresses table if it doesn't exist
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS customer_addresses (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    customer_id INT,
                    order_id INT,
                    address TEXT,
                    delivery_time VARCHAR(20),
                    FOREIGN KEY (customer_id) REFERENCES users(id),
                    FOREIGN KEY (order_id) REFERENCES orders(order_id)
                )
            """)
            
            # Insert customer address
            cursor.execute("""
                INSERT INTO customer_addresses (customer_id, order_id, address, delivery_time)
                VALUES (%s, %s, %s, %s)
            """, (customer_id, order_id, address, delivery_time))
            
            conn.commit()
            flash("Order placed successfully!", "success")
            
            if payment_mode == "Online":
                return redirect(url_for('payment_confirmation', order_id=order_id))
            else:
                return redirect(url_for('order_confirmation', order_id=order_id))
                
        except Exception as e:
            conn.rollback()
            flash(f"Error placing order: {str(e)}", "danger")
        finally:
            cursor.close()
            conn.close()
    
    return render_template('placeorder.html', name=name)

@app.route('/order_confirmation/<int:order_id>')
def order_confirmation(order_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = get_db()
    cursor = conn.cursor(MySQLdb.cursors.DictCursor)
    
    try:
        # Get order details
        cursor.execute("""
            SELECT o.*, ca.address, ca.delivery_time 
            FROM orders o
            JOIN customer_addresses ca ON o.order_id = ca.order_id
            WHERE o.order_id = %s AND o.customer_id = %s
        """, (order_id, session['user_id']))
        
        order = cursor.fetchone()
        
        if not order:
            flash("Order not found", "danger")
            return redirect(url_for('dashboard'))
        
        # Get order items
        cursor.execute("""
            SELECT * FROM order_items WHERE order_id = %s
        """, (order_id,))
        
        items = cursor.fetchall()

        # Check if order has approval status
        cursor.execute("""
            SELECT status, reason FROM order_status WHERE order_id = %s
        """, (order_id,))
        
        status_info = cursor.fetchone()
        approval_status = status_info['status'] if status_info else "Pending Review"
        disapproval_reason = status_info['reason'] if status_info and status_info['status'] == 'disapproved' else None
        
        # Get order progress if approved
        progress = None
        if approval_status == 'approved':
            cursor.execute("""
                SELECT * FROM order_progress WHERE order_id = %s
            """, (order_id,))
            progress = cursor.fetchone()
        
        return render_template('order_confirmation.html', 
                              order=order, 
                              items=items, 
                              approval_status=approval_status,
                              disapproval_reason=disapproval_reason,
                              progress=progress)
    
    except Exception as e:
        flash(f"Error retrieving order details: {str(e)}", "danger")
        return redirect(url_for('dashboard'))
    finally:
        cursor.close()
        conn.close()
        
@app.route('/orders')
def orders():
    if 'user_id' not in session:
        flash("Please login to view orders", "warning")
        return redirect(url_for('login'))
    return render_template('Orders.html')  # Replace with your actual order page


@app.route('/payment_confirmation/<int:order_id>')
def payment_confirmation(order_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = get_db()
    cursor = conn.cursor(MySQLdb.cursors.DictCursor)
    
    try:
        # Update payment status to completed
        cursor.execute("""
            UPDATE orders SET payment_status = 'Completed'
            WHERE order_id = %s AND customer_id = %s
        """, (order_id, session['user_id']))
        
        conn.commit()
        flash("Payment completed successfully!", "success")
        return redirect(url_for('order_confirmation', order_id=order_id))
    
    except Exception as e:
        conn.rollback()
        flash(f"Error processing payment: {str(e)}", "danger")
        return redirect(url_for('dashboard'))
    finally:
        cursor.close()
        conn.close()
        
@app.route('/api/get_orders')
def get_orders():
    if 'user_id' not in session:
        return jsonify({"error": "User not logged in"}), 401
    
    user_id = session['user_id']
    
    conn = get_db()
    cursor = conn.cursor(MySQLdb.cursors.DictCursor)
    
    try:
        # Fetch all orders for the current user
        cursor.execute("""
            SELECT o.*, ca.address, ca.delivery_time 
            FROM orders o
            LEFT JOIN customer_addresses ca ON o.order_id = ca.order_id
            WHERE o.customer_id = %s
            ORDER BY o.date_time DESC
        """, (user_id,))
        
        orders = cursor.fetchall()
        
        # Convert date_time to string format for JSON serialization
        for order in orders:
            if 'date_time' in order and order['date_time']:
                order['date_time'] = order['date_time'].strftime('%Y-%m-%d %H:%M:%S')
        
        # Fetch items for each order
        for order in orders:
            cursor.execute("""
                SELECT * FROM order_items
                WHERE order_id = %s
            """, (order['order_id'],))
            
            order['items'] = cursor.fetchall()
            
            # Get approval status
            cursor.execute("""
                SELECT status, reason FROM order_status 
                WHERE order_id = %s
            """, (order['order_id'],))
            
            status_info = cursor.fetchone()
            if status_info:
                order['approval_status'] = status_info['status']
                order['disapproval_reason'] = status_info['reason']
            else:
                order['approval_status'] = "Pending Review"
                order['disapproval_reason'] = None
                
            # Get order progress if approved
            if order.get('approval_status') == 'approved':
                cursor.execute("""
                    SELECT * FROM order_progress WHERE order_id = %s
                """, (order['order_id'],))
                progress = cursor.fetchone()
                order['progress'] = progress
        
        return jsonify({"orders": orders})
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    finally:
        cursor.close()
        conn.close()
@app.route('/api/update_order_progress', methods=['POST'])
def update_user_order_progress():
    if 'user_id' not in session:
        return jsonify({"error": "User not logged in"}), 401
    
    data = request.json
    order_id = data.get('order_id')
    progress_status = data.get('progress_status')
    value = data.get('value', True)  # Default to True for setting progress
    
    if not order_id or not progress_status:
        return jsonify({"error": "Missing required fields"}), 400
    
    # Validate progress_status
    valid_statuses = ['picked', 'service_completed', 'ready_for_return', 'payment_collected', 'returned']
    if progress_status not in valid_statuses:
        return jsonify({"error": f"Invalid progress status. Must be one of: {', '.join(valid_statuses)}"}), 400
    
    conn = get_db()
    cursor = conn.cursor(MySQLdb.cursors.DictCursor)
    
    try:
        # Verify order belongs to the logged-in user
        cursor.execute("SELECT * FROM orders WHERE order_id = %s AND customer_id = %s", 
                       (order_id, session['user_id']))
        order = cursor.fetchone()
        
        if not order:
            return jsonify({"error": "Order not found or not authorized"}), 403
        
        # Create order_progress table if it doesn't exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_progress (
                id INT AUTO_INCREMENT PRIMARY KEY,
                order_id INT UNIQUE,
                picked BOOLEAN DEFAULT FALSE,
                service_completed BOOLEAN DEFAULT FALSE,
                ready_for_return BOOLEAN DEFAULT FALSE,
                payment_collected BOOLEAN DEFAULT FALSE,
                returned BOOLEAN DEFAULT FALSE,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id) REFERENCES orders(order_id)
            )
        """)
        
        # Check if progress record exists
        cursor.execute("""
            SELECT * FROM order_progress WHERE order_id = %s
        """, (order_id,))
        
        progress = cursor.fetchone()
        
        if not progress:
            # Insert new progress record with the specified status set to value
            fields = ['order_id', progress_status]
            values = [order_id, value]
            
            placeholders = ', '.join(['%s'] * len(fields))
            columns = ', '.join(fields)
            
            cursor.execute(f"""
                INSERT INTO order_progress ({columns})
                VALUES ({placeholders})
            """, values)
        else:
            # Update existing record
            cursor.execute(f"""
                UPDATE order_progress 
                SET {progress_status} = %s, updated_at = NOW()
                WHERE order_id = %s
            """, (value, order_id))
        
        # If status is payment_collected and value is True, update the payment status in orders table
        if progress_status == 'payment_collected' and value:
            cursor.execute("""
                UPDATE orders SET payment_status = 'Completed'
                WHERE order_id = %s AND payment_status = 'Pending'
            """, (order_id,))
        
        conn.commit()
        
        # Fetch updated progress record
        cursor.execute("""
            SELECT * FROM order_progress WHERE order_id = %s
        """, (order_id,))
        updated_progress = cursor.fetchone()
        
        return jsonify({
            "success": True, 
            "message": f"Order progress updated successfully",
            "progress": updated_progress
        })
    
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    
    finally:
        cursor.close()
        conn.close()        
        
@app.route('/contactus', methods=['GET', 'POST'])
def contactus():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        phone = request.form.get('phone', '')  # Use get with default for optional field
        query = request.form['query']
        
        conn = get_db()
        cursor = conn.cursor()
        success = True
        
        try:
            # Create the 'queries' table if it doesn't exist
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS queries (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(100) NOT NULL,
                    email VARCHAR(100) NOT NULL,
                    phone VARCHAR(20),
                    query TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Insert into the 'queries' table
            cursor.execute(
                "INSERT INTO queries (username, email, phone, query) VALUES (%s, %s, %s, %s)",
                (username, email, phone, query)
            )
            conn.commit()
            flash("Your query has been submitted successfully!", "success")
        except Exception as e:
            print(f"Database error: {e}")
            success = False
            flash("Error submitting your query. Please try again later.", "danger")
        finally:
            cursor.close()
            conn.close()
        
        if success:
            # Redirect to dashboard on success
            return redirect(url_for('dashboard'))
        else:
            # Handle error case
            return redirect(url_for('contactus'))
    
    # For GET requests, just render the template
    return render_template('contactus.html')

@app.route('/systems')
def systems():
    return render_template('systems.html')

if __name__ == '__main__':
    app.run(debug=True)