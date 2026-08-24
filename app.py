from datetime import date, timedelta
import io
import pandas as pd
import sqlite3
import streamlit as st
import streamlit.components.v1 as components

# 🔑 กำหนดชื่อไฟล์ฐานข้อมูลให้ชัดเจนตรงนี้
DB_FILE = "pharmacy_stock.db"

# --- FIX: เปิดโหมด WAL (Write-Ahead Logging) ให้ SQLite ครั้งเดียวตอนเริ่มแอป ---
# โหมด WAL ช่วยให้อ่านข้อมูลพร้อมกันได้หลาย connection ระหว่างที่มีอีก connection
# กำลังเขียนอยู่ ลดโอกาสเจอ "database is locked" ได้มาก (ค่านี้ถูกจำไว้ในตัวไฟล์ .db
# เอง ตั้งครั้งเดียวก็พอ แต่ตั้งซ้ำได้ทุกครั้งที่เปิดแอปโดยไม่มีผลเสีย)
try:
    _wal_conn = sqlite3.connect(DB_FILE, timeout=30)
    _wal_conn.execute("PRAGMA journal_mode=WAL;")
    _wal_conn.execute("PRAGMA busy_timeout=30000;")
    _wal_conn.close()
except Exception:
    pass

# ==========================================
# 🔄 เช็คสถานะการเข้าสู่ระบบจาก URL เมื่อกด F5 รีเฟรชหน้าจอ
# ==========================================
if "logged_in" not in st.session_state or not st.session_state.logged_in:
  role_param = st.query_params.get("user_role") or st.query_params.get(
      "role"
  )
  username_param = st.query_params.get("username", "")

  if st.query_params.get("logged_in") == "true" and username_param:
    st.session_state.logged_in = True
    st.session_state.username = username_param

    all_menus_list = [
        "📊 ภาพรวมระบบ (Dashboard)",
        "📦 จัดการสินค้า & Import",
        "📥 รับเข้ายา (Stock In)",
        "📤 เบิกออกยา (Stock Out / FEFO)",
        "⚙️ ปรับปรุงสต็อก (Adjust Stock)",
        "⚙️ จัดการฐานข้อมูลหลัก (Supplier)",
        "📑 รายงาน (Reports)",
        "📄 จัดการใบสั่งซื้อ (PO)",
        "🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า",
        "📦 ระบบติดตาม PO และการวางบิล"
    ]

    try:
      conn = sqlite3.connect(DB_FILE, timeout=30)
      cursor = conn.cursor()
      cursor.execute(
          "SELECT role, permissions FROM users WHERE username = ?",
          (username_param,),
      )
      user_db_data = cursor.fetchone()
      conn.close()

      if user_db_data:
        db_role, user_perms = user_db_data
        st.session_state.role = (
            db_role
            if db_role and db_role != "None"
            else ("Administrator" if username_param == "admin" else "Staff")
        )

        if st.session_state.role in ["Admin", "Administrator"]:
          st.session_state["allowed_menus"] = all_menus_list
        elif user_perms:
          st.session_state["allowed_menus"] = [
              p.strip() for p in user_perms.split(",") if p.strip()
          ]
        else:
          st.session_state["allowed_menus"] = [
              "📊 ภาพรวมระบบ (Dashboard)",
              "📥 รับเข้ายา (Stock In)",
              "📤 เบิกออกยา (Stock Out / FEFO)",
              "⚙️ จัดการฐานข้อมูลหลัก (Supplier)",
              "📄 จัดการใบสั่งซื้อ (PO)",
              "🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า"
          ]
      else:
        st.session_state.role = role_param or "Staff"
        if st.session_state.role in ["Admin", "Administrator"]:
          st.session_state["allowed_menus"] = all_menus_list
        else:
          st.session_state["allowed_menus"] = [
              "📊 ภาพรวมระบบ (Dashboard)",
              "📥 รับเข้ายา (Stock In)",
              "📤 เบิกออกยา (Stock Out / FEFO)",
              "⚙️ จัดการฐานข้อมูลหลัก (Supplier)",
              "📄 จัดการใบสั่งซื้อ (PO)",
              "🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า"
          ]
    except Exception:
      st.session_state.role = role_param or "Staff"
      st.session_state["allowed_menus"] = [
          "📊 ภาพรวมระบบ (Dashboard)",
          "📥 รับเข้ายา (Stock In)",
          "📤 เบิกออกยา (Stock Out / FEFO)",
          "⚙️ จัดการฐานข้อมูลหลัก (Supplier)",
          "📄 จัดการใบสั่งซื้อ (PO)",
          "🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า"
      ]

# ==========================================
# 🖨️ ฟังก์ชันกลางสำหรับสั่งปริ้นท์ทุกหน้า (ปรับปรุงใหม่สวยงามและไม่โดนตัด)
# ==========================================
def render_print_button(df, title_text="รายงานระบบสต็อกยา", key_name=None):
    if not df.empty:
        # 1. แปลงค่าว่าง/NaN ให้เป็นช่องว่าง เพื่อความสะอาดตาบนตาราง
        df_clean = df.fillna("")
        
        html_table = df_clean.to_html(index=False, classes='table table-striped')
        
        # 2. คำนวณความสูงของกล่องแบบยืดหยุ่นตามจำนวนแถว ป้องกันปุ่มถูกตัด
        dynamic_height = max(350, 200 + (len(df) * 48))
        
        print_code = f"""
        <html>
        <head>
            <meta charset="utf-8">
            <title>{title_text}</title>
            <style>
                body {{ 
                    font-family: 'Tahoma', sans-serif; 
                    padding: 10px; 
                    color: #333; 
                    background-color: #ffffff;
                }}
                h3 {{ margin-bottom: 12px; font-size: 16px; color: #2c3e50; }}
                table {{ border-collapse: collapse; width: 100%; margin-top: 5px; margin-bottom: 15px; }}
                th, td {{ border: 1px solid #dee2e6; padding: 8px 12px; text-align: left; font-size: 13px; }}
                th {{ background-color: #f1f3f5; color: #333; font-weight: bold; }}
                tr:nth-child(even) {{ background-color: #f8f9fa; }}
                @media print {{
                    .no-print {{ display: none !important; }}
                }}
            </style>
        </head>
        <body>
            <h3>📑 {title_text}</h3>
            {html_table}
            <div class="no-print" style="margin-top: 15px; margin-bottom: 20px;">
                <button onclick="window.print();" style="padding: 10px 20px; font-size: 14px; background-color: #2e7d32; color: white; border: none; border-radius: 5px; cursor: pointer; font-weight: bold; font-family: 'Tahoma', sans-serif; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">🖨️ พิมพ์รายงานนี้</button>
            </div>
        </body>
        </html>
        """
        components.html(print_code, height=dynamic_height)

# ==========================================
# 🛠️ ตั้งค่าระบบฐานข้อมูลและ Streamlit
# ==========================================
import streamlit as st
import pandas as pd
import sqlite3
import datetime
import uuid

# 1. ตั้งค่าหน้าจอ Streamlit (ต้องอยู่บรรทัดแรกๆ เสมอ)
st.set_page_config(page_title="ระบบสต็อกยา FEFO", page_icon="💊", layout="wide")

# เช็คสถานะการล็อกอินจาก URL อัตโนมัติ ป้องกันหลุดตอนกด F5
if "logged_in" not in st.session_state:
    if st.query_params.get("logged_in") == "true":
        st.session_state["logged_in"] = True
        st.session_state["role"] = st.query_params.get("role", "Staff")
        st.session_state["username"] = st.query_params.get("username", "User")
    else:
        st.session_state["logged_in"] = False

DB_FILE = 'pharmacy_stock.db'

# 📌 บังคับอัปเดตโครงสร้างฐานข้อมูลตาราง stock_lots ให้มีคอลัมน์รองรับเสมอ
def upgrade_database():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    cursor = conn.cursor()
    cols_to_add = [
        ("supplier", "TEXT"),
        ("cost", "REAL"),
        ("invoice_no", "TEXT")
    ]
    for col_name, col_type in cols_to_add:
        try:
            cursor.execute(f"ALTER TABLE stock_lots ADD COLUMN {col_name} {col_type}")
            conn.commit()
        except sqlite3.OperationalError:
            pass # ถ้ามีคอลัมน์อยู่แล้ว ระบบจะข้ามให้อัตโนมัติ ไม่ Error
    conn.close()

# สั่งรันฟังก์ชันอัปเดตทันทีเมื่อเปิดโปรแกรม
upgrade_database()

# ==========================================
# 🔐 ระบบจัดการผู้ใช้งาน (Users & Authentication)
# ==========================================
def init_user_db():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    cursor = conn.cursor()
    
    # 1. สร้างตาราง users (กรณีเป็นฐานข้อมูลใหม่)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            role TEXT,
            permissions TEXT
        )
    ''')
    
    # 2. ตรวจสอบคอลัมน์ที่มีอยู่จริงในฐานข้อมูลปัจจุบันแบบแม่นยำ
    cursor.execute("PRAGMA table_info(users)")
    existing_columns = [column[1] for column in cursor.fetchall()]
    
    # ถ้ายังไม่มีคอลัมน์ role ให้เพิ่มเข้าไป
    if 'role' not in existing_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN role TEXT")
        conn.commit()
        
    # ถ้ายังไม่มีคอลัมน์ permissions ให้เพิ่มเข้าไป
    if 'permissions' not in existing_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN permissions TEXT")
        conn.commit()
        
    # รายการเมนูทั้งหมดในระบบ
    all_menus_str = "📊 ภาพรวมระบบ (Dashboard),📦 จัดการสินค้า & Import,📥 รับเข้ายา (Stock In),📤 เบิกออกยา (Stock Out / FEFO),⚙️ ปรับปรุงสต็อก (Adjust Stock),⚙️ จัดการฐานข้อมูลหลัก (Supplier),📑 รายงาน (Reports),📄 จัดการใบสั่งซื้อ (PO),🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า"
    
    # เช็คว่ามี Admin หรือยัง ถ้ายังให้สร้างค่าเริ่มต้น
    cursor.execute("SELECT COUNT(*) FROM users WHERE username = 'admin'")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO users (username, password, role, permissions) VALUES (?, ?, ?, ?)", 
                       ("admin", "1234", "Administrator", all_menus_str))
        conn.commit()
    else:
        # บังคับให้ admin มีสิทธิ์ครบทุกเมนูเสมอ
        cursor.execute("UPDATE users SET role = 'Administrator', permissions = ? WHERE username = 'admin'", (all_menus_str,))
        conn.commit()
        
    conn.close()

init_user_db()

# ตรวจสอบสถานะการเข้าสู่ระบบใน Session State
if 'logged_in' not in st.session_state:
    st.session_state['logged_in'] = False
if 'username' not in st.session_state:
    st.session_state['username'] = ""
if 'role' not in st.session_state:
    st.session_state['role'] = ""

# ถ้ายังไม่ล็อกอิน ให้แสดงหน้า Login และหยุดการทำงานด้านล่างไว้ก่อน
if not st.session_state['logged_in']:
    st.title("🔐 เข้าสู่ระบบคลังยาและเวชภัณฑ์ (Stock Card)")
    
    with st.form("login_form"):
        username_input = st.text_input("ชื่อผู้ใช้งาน (Username)")
        password_input = st.text_input("รหัสผ่าน (Password)", type="password")
        submit_btn = st.form_submit_button("🔑 เข้าสู่ระบบ", type="primary")
        
        if submit_btn:
            conn = sqlite3.connect(DB_FILE, timeout=30)
            cursor = conn.cursor()
            # 📌 เพิ่ม permissions เข้าไปในการ Query ด้วย
            cursor.execute("SELECT password, role, permissions FROM users WHERE username = ?", (username_input,))
            user_data = cursor.fetchone()
            conn.close()
            
            if user_data and user_data[0] == password_input:
                st.session_state['logged_in'] = True
                st.session_state['username'] = username_input
                
                user_role = user_data[1]
                user_perms = user_data[2]  # ดึงสิทธิ์เมนูที่บันทึกไว้

                st.query_params["logged_in"] = "true"
                st.query_params["user_role"] = (
                    user_role  # 👈 เปลี่ยนจาก "role" เป็น "user_role" ให้ตรงกับข้างบน
                )
                st.query_params["username"] = username_input
                
                if not user_role or user_role == 'None':
                    user_role = 'Administrator' if username_input == 'admin' else 'Staff'
                    
                st.session_state['role'] = user_role
                
                # รายการเมนูทั้งหมด
                all_menus_list = [
                    "📊 ภาพรวมระบบ (Dashboard)",
                    "📦 จัดการสินค้า & Import",
                    "📥 รับเข้ายา (Stock In)",
                    "📤 เบิกออกยา (Stock Out / FEFO)",
                    "⚙️ ปรับปรุงสต็อก (Adjust Stock)",
                    "⚙️ จัดการฐานข้อมูลหลัก (Supplier)",
                    "📑 รายงาน (Reports)",
                    "📄 จัดการใบสั่งซื้อ (PO)",
                    "🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า",
                    "📦 ระบบติดตาม PO และการวางบิล"
                ]
                
                # กำหนดสิทธิ์เมนูลงใน Session State ตามที่บันทึกไว้ใน DB
                if user_role == 'Administrator':
                    st.session_state['allowed_menus'] = all_menus_list
                elif user_perms:
                    st.session_state['allowed_menus'] = [p.strip() for p in user_perms.split(",") if p.strip()]
                else:
                    st.session_state['allowed_menus'] = ["ภาพรวมระบบ (Dashboard)"]
                
                st.success("🎉 เข้าสู่ระบบสำเร็จ!")
                st.rerun()
            else:
                st.error("❌ ชื่อผู้ใช้งานหรือรหัสผ่านไม่ถูกต้อง")
                
    st.stop() # หยุดการทำงานหน้าหลักจนกว่าจะล็อกอินผ่าน

# ==========================================
# 👥 เมนูจัดการผู้ใช้งาน (เฉพาะผู้มีสิทธิ์ Administrator)
# ==========================================
if st.session_state.get('role') == 'Administrator':
    st.sidebar.markdown("---")
    with st.sidebar.expander("👥 จัดการผู้ใช้งานระบบ"):
        st.markdown("##### ➕ เพิ่มผู้ใช้งานใหม่พร้อมกำหนดสิทธิ์")
        new_username = st.text_input("ชื่อผู้ใช้งานใหม่", key="new_user_input")
        new_password_val = st.text_input("รหัสผ่านเริ่มต้น", type="password", key="new_pass_input")
        new_role = st.selectbox("กำหนดระดับสิทธิ์", ["Staff (พนักงานทั่วไป)", "Administrator (ผู้ดูแลระบบ)"], key="new_role_input")
        
        st.markdown("📌 **เลือกเมนูที่อนุญาตให้เข้าถึง:**")
        all_menus_list = [
            "📊 ภาพรวมระบบ (Dashboard)",
            "📦 จัดการสินค้า & Import",
            "📥 รับเข้ายา (Stock In)",
            "📤 เบิกออกยา (Stock Out / FEFO)",
            "⚙️ ปรับปรุงสต็อก (Adjust Stock)",
            "⚙️ จัดการฐานข้อมูลหลัก (Supplier)",
            "📑 รายงาน (Reports)",
            "📄 จัดการใบสั่งซื้อ (PO)",
            "🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า",
            "📦 ระบบติดตาม PO และการวางบิล"
        ]
        
        selected_menus = []
        for menu_name in all_menus_list:
            # ค่าเริ่มต้น: ถ้าเป็น Admin จะติ๊กให้หมด, ถ้า Staff จะติ๊กเฉพาะเมนูทั่วไป
            default_checked = True if "Administrator" in new_role else (menu_name in ["📊 ภาพรวมระบบ (Dashboard)", "📥 รับเข้ายา (Stock In)", "📤 เบิกออกยา (Stock Out / FEFO)", "⚙️ จัดการฐานข้อมูลหลัก (Supplier)", "📑 รายงาน (Reports)", "📄 จัดการใบสั่งซื้อ (PO)", "🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า", "📦 ระบบติดตาม PO และการวางบิล"])
            
            if st.checkbox(menu_name, value=default_checked, key=f"chk_{menu_name}"):
                selected_menus.append(menu_name)
                
        if st.button("💾 บันทึกผู้ใช้ใหม่", use_container_width=True, key="btn_create_user"):
            if not new_username.strip() or not new_password_val.strip():
                st.warning("⚠️ กรุณากรอกชื่อผู้ใช้และรหัสผ่านให้ครบถ้วน")
            elif not selected_menus:
                st.warning("⚠️ กรุณาเลือกสิทธิ์เข้าถึงอย่างน้อย 1 เมนู")
            else:
                try:
                    conn_u = sqlite3.connect(DB_FILE, timeout=30)
                    cursor_u = conn_u.cursor()
                    role_str = "Administrator" if "Administrator" in new_role else "Staff"
                    
                    # ถ้าเป็น Administrator ให้สิทธิ์ครบทั้งหมดอัตโนมัติ
                    if role_str == "Administrator":
                        perms_to_save = ",".join(all_menus_list)
                    else:
                        perms_to_save = ",".join(selected_menus)
                    
                    cursor_u.execute("INSERT INTO users (username, password, role, permissions) VALUES (?, ?, ?, ?)", 
                                   (new_username.strip(), new_password_val.strip(), role_str, perms_to_save))
                    conn_u.commit()
                    conn_u.close()
                    st.success(f"✅ เพิ่มผู้ใช้ '{new_username.strip()}' สำเร็จเรียบร้อย")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error(f"❌ ชื่อผู้ใช้งาน '{new_username.strip()}' นี้มีอยู่ในระบบแล้ว")
                except Exception as e:
                    st.error(f"❌ เกิดข้อผิดพลาด: {e}")

        st.markdown("---")
        st.markdown("##### 📋 รายชื่อผู้ใช้งานทั้งหมด")
        conn_u = sqlite3.connect(DB_FILE, timeout=30)
        df_users = pd.read_sql_query("SELECT user_id AS 'ID', username AS 'ชื่อผู้ใช้', role AS 'สิทธิ์' FROM users", conn_u)
        conn_u.close()
        
        if not df_users.empty:
            st.dataframe(df_users, use_container_width=True, hide_index=True)
            
            user_to_delete = st.selectbox("เลือกผู้ใช้ที่ต้องการลบ", df_users['ชื่อผู้ใช้'].tolist(), key="del_user_select")
            if user_to_delete != "admin":
                if st.button("🗑️ ลบผู้ใช้งานนี้", type="primary", use_container_width=True, key="btn_del_user"):
                    conn_u = sqlite3.connect(DB_FILE, timeout=30)
                    cursor_u = conn_u.cursor()
                    cursor_u.execute("DELETE FROM users WHERE username = ?", (user_to_delete,))
                    conn_u.commit()
                    conn_u.close()
                    st.success(f"🗑️ ลบผู้ใช้งาน '{user_to_delete}' เรียบร้อยแล้ว")
                    st.rerun()
            else:
                st.caption("🔒 บัญชี admin หลัก ไม่สามารถลบได้")    

            st.markdown("---")
            st.markdown("##### ✏️ แก้ไขสิทธิ์ผู้ใช้งาน")
            
            # ดึงรายชื่อผู้ใช้งานทั้งหมดขึ้นมาเลือก
            conn_u = sqlite3.connect(DB_FILE, timeout=30)
            cursor_u = conn_u.cursor()
            cursor_u.execute("SELECT username FROM users")
            users_data = cursor_u.fetchall()
            users_list = [row[0] for row in users_data]
            conn_u.close()

            if users_list:
                selected_user = st.selectbox("เลือกชื่อผู้ใช้งานที่ต้องการปรับสิทธิ์", users_list, key="edit_select_user")
                
                # ดึงสิทธิ์ปัจจุบันของ User คนนั้น
                conn_u = sqlite3.connect(DB_FILE, timeout=30)
                cursor_u = conn_u.cursor()
                cursor_u.execute("SELECT permissions FROM users WHERE username = ?", (selected_user,))
                user_perm_result = cursor_u.fetchone()
                conn_u.close()
                
                current_permissions = user_perm_result[0] if user_perm_result and user_perm_result[0] else ""

                st.markdown(f"**กำหนดสิทธิ์สำหรับ: `{selected_user}`**")
                
                updated_perms_list = []
                for menu_name in all_menus_list:
                    is_already_has = menu_name in current_permissions
                    if st.checkbox(menu_name, value=is_already_has, key=f"edit_perm_{selected_user}_{menu_name}"):
                        updated_perms_list.append(menu_name)

                if st.button("💾 บันทึกการแก้ไขสิทธิ์", use_container_width=True, key="btn_save_edit_perm"):
                    new_permissions_str = ",".join(updated_perms_list)
                    
                    conn_u = sqlite3.connect(DB_FILE, timeout=30)
                    cursor_u = conn_u.cursor()
                    cursor_u.execute("UPDATE users SET permissions = ? WHERE username = ?", (new_permissions_str, selected_user))
                    conn_u.commit()
                    conn_u.close()
                    
                    st.success(f"✅ อัปเดตสิทธิ์ของ '{selected_user}' สำเร็จแล้วจ้า!")
                    st.rerun()    
    
# ==========================================
# 👤 เมนูด้านข้างเมื่อเข้าสู่ระบบแล้ว (Sidebar & User Menu)
# ==========================================
st.sidebar.success(f"👤 ผู้ใช้งาน: {st.session_state.get('username')} \nสิทธิ์: {st.session_state.get('role')}")

if st.sidebar.button("🚪 ออกจากระบบ", use_container_width=True):
    st.session_state['logged_in'] = False
    st.session_state['username'] = ""
    st.session_state['role'] = ""
    st.query_params.clear()  # ล้างค่า URL ทิ้งตอนออกจากระบบ
    st.rerun()

st.sidebar.markdown("---")

# ==========================================
# 🛠️ ฟังก์ชันจัดการข้อมูล (Helper Functions)
# ==========================================

def get_existing_suppliers():
    # ใช้ DB_FILE ที่ประกาศไว้ด้านบนได้เลย จะได้ไม่งง
    conn = sqlite3.connect(DB_FILE, timeout=30) 
    cursor = conn.cursor()
    # ดึงชื่อที่ไม่ซ้ำกัน
    cursor.execute("SELECT DISTINCT supplier FROM products WHERE supplier IS NOT NULL AND supplier != ''")
    suppliers = [row[0] for row in cursor.fetchall()]
    conn.close()
    return suppliers

# 📌 ฟังก์ชันเคลียร์ Widget Keys ใน session_state
def clear_widget_keys(prefix):
    keys_to_delete = [k for k in st.session_state.keys() if k.startswith(prefix)]
    for k in keys_to_delete:
        del st.session_state[k]

# 📌 ฟังก์ชันสร้างฐานข้อมูลจริง (มีตัวเดียว ไม่ซ้ำซ้อน)
def init_db():
    conn = sqlite3.connect(DB_FILE, timeout=30)
    cursor = conn.cursor()
    
    # 1. สร้างตาราง products (เพิ่มช่อง shelf และ supplier ไว้รองรับกรณีสร้างใหม่)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_code TEXT UNIQUE,
            barcode TEXT UNIQUE,
            name TEXT,
            min_qty INTEGER,
            category TEXT,
            unit TEXT,
            shelf TEXT,
            supplier TEXT
        )
    ''')
    # 📌 เพิ่มตารางเก็บข้อมูล Supplier ตรงนี้จ้า
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_name TEXT UNIQUE,
            contact_person TEXT,
            phone TEXT,
            address TEXT
        )
    """)
    
    # 📌 ป้องกันกรณีมีตารางอยู่แล้ว ให้รันคำสั่งเพิ่มคอลัมน์อัตโนมัติถ้ายังไม่มี
    try:
        cursor.execute('ALTER TABLE products ADD COLUMN shelf TEXT')
    except sqlite3.OperationalError:
        pass 
        
    try:
        cursor.execute('ALTER TABLE products ADD COLUMN supplier TEXT')
    except sqlite3.OperationalError:
        pass 

    # 2. ตารางล๊อตยา (stock_lots) พร้อมเพิ่มฟิลด์รองรับ Supplier, ต้นทุน และเลขที่ใบรับเข้า
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_lots (
            lot_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            lot_number TEXT,
            qty_initial INTEGER,
            qty_remaining INTEGER,
            expiry_date TEXT,
            receive_date TEXT,
            supplier TEXT,
            cost REAL,
            invoice_no TEXT,
            FOREIGN KEY (product_id) REFERENCES products (product_id)
        )
    ''')
    
    # 3. ตารางประวัติเคลื่อนไหวสต็อก (stock_movement)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_movement (
            movement_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            lot_id INTEGER,
            lot_number TEXT,
            type TEXT,
            qty INTEGER,
            movement_date TEXT,
            note TEXT,
            FOREIGN KEY (product_id) REFERENCES products (product_id)
        )
    ''')

    # 4. ตารางผู้ใช้งานระบบ (users) และเพิ่มบัญชีแอดมินเริ่มต้น
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT
        )
    ''')

    # 📌 เอาโค้ดสร้างตาราง purchase_orders มาไว้ตรงนี้ (ให้มันรันทุกครั้งที่เปิดแอป)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS purchase_orders (
            po_id INTEGER PRIMARY KEY AUTOINCREMENT,
            po_number TEXT UNIQUE,
            supplier_name TEXT,
            order_date TEXT,
            total_amount REAL,
            discount REAL,
            vat REAL,
            grand_total REAL,
            status TEXT
        )
    """)
    
    # เช็กดูว่ามีข้อมูลผู้ใช้อยู่หรือยัง ถ้ายังไม่มี ให้สร้างบัญชีเริ่มต้น (Username: admin, Password: 1234)
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO users (username, password) VALUES (?, ?)", ('admin', '1234'))
    
    conn.commit()
    conn.close()

init_db()

# --- ระบบสำรองข้อมูลอัตโนมัติ (Auto-Backup) ---
import shutil
import os
import datetime

def run_auto_backup():
    backup_folder = "backup_store"
    if not os.path.exists(backup_folder):
        os.makedirs(backup_folder)
        
    today_str = datetime.date.today().strftime('%Y%m%d')
    backup_file_path = os.path.join(backup_folder, f"stock_auto_{today_str}.db")
    
    if os.path.exists(DB_FILE) and not os.path.exists(backup_file_path):
        try:
            shutil.copy(DB_FILE, backup_file_path)
            st.toast("💾 ระบบได้ทำการสำรองข้อมูล (Auto-Backup) ของวันนี้เรียบร้อยแล้ว", icon="✅")
        except Exception as e:
            st.error(f"⚠️ เกิดข้อผิดพลาดในการสำรองข้อมูลอัตโนมัติ: {e}")

# รันฟังก์ชัน Auto-Backup ทันทีหลังเปิดระบบและสร้าง DB เสร็จ
run_auto_backup()

# ==========================================
# 🧭 สร้างเมนูหลักใน Sidebar
# ==========================================
st.sidebar.markdown("### 💊 Stock Card ร้านรักษ์สาขา 2 ")
st.sidebar.markdown("เลือกหน้าการทำงาน:")

# ดึงสิทธิ์เมนูที่ผู้ใช้คนนี้ได้รับอนุญาตจาก Session State มาแสดง
allowed_menus = st.session_state.get('allowed_menus', ["ภาพรวมระบบ (Dashboard)"])

if not allowed_menus:
    allowed_menus = ["ภาพรวมระบบ (Dashboard)"]

# กำหนดให้ index เริ่มต้นอยู่ที่เมนูแรกสุดที่มีสิทธิ์เสมอ (ป้องกันหน้าจอว่าง)
menu = st.sidebar.radio("เลือกหน้าการทำงาน:", allowed_menus, index=0, label_visibility="collapsed")

# ==========================================
# 🔄 ระบบเช็คการเปลี่ยนหน้า เพื่อเคลียร์ค่าค้างใน session_state
# ==========================================
if 'last_menu' not in st.session_state:
    st.session_state['last_menu'] = menu

if st.session_state['last_menu'] != menu:
    # ล้างข้อมูลและ Widget Keys ของหน้า Stock In
    if 'stock_in_items' in st.session_state:
        del st.session_state['stock_in_items']
    clear_widget_keys("in_")
    
    # ล้างข้อมูลและ Widget Keys ของหน้า Stock Out
    if 'stock_out_items' in st.session_state:
        del st.session_state['stock_out_items']
    clear_widget_keys("out_")
    
    # เคลียร์ Widget Keys ของหน้า Adjust Stock หรือหน้าอื่นๆ เพิ่มเติมเผื่อไว้
    clear_widget_keys("adj_")
    
    st.session_state['last_menu'] = menu

# ==========================================
# --- ปุ่ม Backup ---
# ==========================================
with st.sidebar:
    st.markdown("---")
    with st.expander("💾 สำรองข้อมูลระบบ (Backup)"):
        if os.path.exists(DB_FILE):
            with open(DB_FILE, "rb") as f:
                st.download_button(
                    label="📥 ดาวน์โหลดไฟล์ฐานข้อมูล (.db)",
                    data=f,
                    file_name=f"stock_backup_{datetime.date.today().strftime('%Y%m%d')}.db",
                    mime="application/octet-stream",
                    use_container_width=True
                )    

# ==========================================
# 1. 📊 ภาพรวมระบบ (Dashboard)
# ==========================================
if menu == "📊 ภาพรวมระบบ (Dashboard)":
    st.title("📊 ภาพรวมระบบ (Dashboard)")
    conn = sqlite3.connect(DB_FILE, timeout=30)
    
    col1, col2, col3 = st.columns(3)
    total_prod = pd.read_sql_query("SELECT COUNT(*) as cnt FROM products", conn).iloc[0]['cnt']
    total_lots = pd.read_sql_query("SELECT COUNT(*) as cnt FROM stock_lots WHERE qty_remaining > 0", conn).iloc[0]['cnt']
    st_val = pd.read_sql_query("SELECT SUM(qty_remaining) as sum_qty FROM stock_lots", conn).iloc[0]['sum_qty']
    
    with col1:
        st.metric("📦 รายการยาทั้งหมด", f"{total_prod} รายการ")
    with col2:
        st.metric("🏷️ ล็อตยาคงเหลือในคลัง", f"{total_lots} ล็อต")
    with col3:
        st.metric("💊 จำนวนเม็ด/ชิ้น คงเหลือรวม", f"{st_val if st_val else 0:,.0f}")
        
    st.markdown("---")
    st.subheader("⚠️ แจ้งเตือนสำคัญ (Alerts)")
    
    col_alert1, col_alert2 = st.columns(2)
    with col_alert1:
        st.markdown("### ⏳ ยาใกล้หมดอายุ (ภายใน 180 วัน)")
    
        warning_date = (date.today() + timedelta(days=180)).strftime('%Y-%m-%d')
        
        expired_query = f"""
            SELECT p.product_code AS 'รหัสยา', p.barcode AS 'Barcode', p.name AS 'ชื่อยา', 
                l.lot_number AS 'เลขล็อต', l.qty_remaining AS 'คงเหลือ', p.unit AS 'หน่วย', l.expiry_date AS 'วันหมดอายุ' 
            FROM stock_lots l 
            JOIN products p ON l.product_id = p.product_code 
            WHERE l.qty_remaining > 0 AND l.expiry_date <= '{warning_date}'
            ORDER BY l.expiry_date ASC
        """
        
        df_expired = pd.read_sql_query(expired_query, conn)
        if not df_expired.empty:
            render_print_button(df_expired, title_text="รายงานยาใกล้หมดอายุ", key_name="btn_expired")
        else:
            st.success("✨ ไม่มีล็อตยาที่ใกล้หมดอายุในระยะเวลา 180 วันนี้")
            
    with col_alert2:
        st.markdown("#### 📉 ยาที่ต่ำกว่าจุดสั่งซื้อ (Min Stock)")
        min_query = '''
            SELECT p.product_code AS 'รหัสยา', p.barcode AS 'Barcode', p.name AS 'ชื่อยา', p.min_qty AS 'ขั้นต่ำ(Min)', 
                   COALESCE(SUM(l.qty_remaining), 0) AS 'คงเหลือปัจจุบัน', p.unit AS 'หน่วย'
            FROM products p
            LEFT JOIN stock_lots l ON p.product_code = l.product_id AND l.qty_remaining > 0
            GROUP BY p.product_code
            HAVING COALESCE(SUM(l.qty_remaining), 0) <= p.min_qty
        '''
        df_min = pd.read_sql_query(min_query, conn)
        if not df_min.empty:
            render_print_button(df_min, title_text="รายงานยาต่ำกว่าจุดสั่งซื้อ Min Stock", key_name="btn_min_stock")
        else:
            st.success("✨ สต็อกยาทุกรายการอยู่เหนือระดับขั้นต่ำ (Min Stock)")
    conn.close()

# ==========================================
# 2. 📦 จัดการสินค้า & Import
# ==========================================
elif "📦 จัดการสินค้า & Import" in menu:
    st.title("📦 จัดการข้อมูลสินค้าและนำเข้า (Product Management)")
    conn = sqlite3.connect(DB_FILE, timeout=30)
    
    # 1. ดึงรายชื่อ Supplier จากฐานข้อมูลมาเตรียมไว้สำหรับทำ Dropdown
    df_sup = pd.read_sql_query("SELECT supplier_name FROM suppliers", conn)
    supplier_options = df_sup['supplier_name'].tolist() if not df_sup.empty else []
    
    tab1, tab2, tab3 = st.tabs(["➕ เพิ่มสินค้าใหม่", "📥 นำเข้าข้อมูลด้วย Excel (Import)", "🔐 แก้ไข/ลบสินค้า"])
    with tab1:
        st.subheader("➕ เพิ่มรายการสินค้าใหม่")
        
        col1, col2 = st.columns(2)
        with col1:
            product_code = st.text_input("รหัสยา (Product Code)", key="add_product_code")
            barcode = st.text_input("Barcode (สามารถเพิ่มภายหลัง)", key="main_barcode_input")
            name = st.text_input("ชื่อยา (Product Name)", key="add_name")
            shelf = st.text_input("ตำแหน่งจัดเก็บ (Shelf) เช่น ชั้น A1", key="add_shelf")
            
        with col2:
            min_qty = st.number_input("จำนวนสต็อกขั้นต่ำ (Min Qty)", min_value=0, key="add_min_qty")
            category = st.selectbox("หมวดหมู่ยา", ["-", "ยาควบคุมพิเศษ", "ยาอันตราย", "ยาสามัญประจำบ้าน", "ยาแผนโบราณ", "เวชภัณฑ์/เครื่องสำอาง", "อื่นๆ"], key="add_category")
            unit = st.selectbox("หน่วย", ["-", "เม็ด", "แผง", "กล่อง", "ชุด", "ชิ้น", "อื่นๆ"], key="add_unit")
            
            # 🟢 เปลี่ยนจาก st.text_input เป็น st.selectbox ดึงรายชื่อจากตารางกลาง
            if not supplier_options:
                st.warning("⚠️ ยังไม่มีรายชื่อ Supplier ในระบบ (กรุณาไปเพิ่มที่เมนู 'จัดการฐานข้อมูลหลัก (Supplier)')")
                supplier = st.text_input("แหล่งที่ซื้อมา (Supplier)", value="-", key="add_supplier")
            else:
                supplier = st.selectbox(
                    "แหล่งที่ซื้อมา (Supplier)",
                    options=supplier_options,
                    key="add_supplier_select"
                )
            
        submitted = st.button("💾 บันทึกสินค้าใหม่", type="primary", key="btn_save_product")
        
        if submitted:
            # 1. เช็กเฉพาะรหัสยาและชื่อยาให้ครบถ้วน (Barcode ปล่อยว่างได้)
            if not product_code.strip() or not name.strip():
                st.error("❌ กรุณากรอกข้อมูลรหัสยา และชื่อยา ให้ครบถ้วน")
            else:
                try:
                    c_conn = sqlite3.connect(DB_FILE, timeout=30)
                    cursor = c_conn.cursor()
                    
                    # 2. เช็กซ้ำ: ถ้ายกรอก Barcode มาค่อยเช็กทั้งรหัสและบาร์โค้ด, ถ้าไม่กรอกเช็กแค่รหัสยา
                    if barcode.strip():
                        cursor.execute('''
                            SELECT * FROM products WHERE product_code = ? OR barcode = ?
                        ''', (product_code.strip(), barcode.strip()))
                    else:
                        cursor.execute('''
                            SELECT * FROM products WHERE product_code = ?
                        ''', (product_code.strip(),))
                        
                    existing_item = cursor.fetchone()
                    
                    if existing_item:
                        st.error("❌ รหัสยา หรือ Barcode ซ้ำกับที่มีในระบบแล้ว กรุณาตรวจสอบอีกครั้ง")
                    else:
                        # 3. บันทึกข้อมูลลงฐานข้อมูลจริง
                        cursor.execute('''
                            INSERT INTO products (product_code, barcode, name, min_qty, category, unit, shelf, supplier)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        ''', (product_code.strip(), barcode.strip(), name.strip(), min_qty, category, unit, shelf, supplier.strip() if supplier else "-"))
                        c_conn.commit()
                        st.success("✅ บันทึกสินค้าใหม่สำเร็จ!")
                    
                    c_conn.close()
                except Exception as e:
                    st.error(f"เกิดข้อผิดพลาด: {e}")       
    
    # ปิดการเชื่อมต่อฐานข้อมูลหลักของหน้านี้เมื่อใช้งานเสร็จ
    conn.close()
                        
    # ==========================================
    # TAB 2: นำเข้าข้อมูลด้วย Excel & ตารางสินค้าพร้อมพิมพ์
    # ==========================================
    with tab2:
        st.subheader("📥 นำเข้าข้อมูลสินค้าผ่านไฟล์ Excel (.xlsx)")

        # --- ส่วนเพิ่มปุ่มโหลด Template ---
        st.markdown("💡 **คำแนะนำ:** หากยังไม่มีไฟล์ข้อมูล สามารถโหลด Template เพื่อนำไปกรอกข้อมูล")
        
        template_data = {
            'product_code': ['MED-001'],
            'barcode': ['8851234560011'],
            'name': ['Paracetamol 500 mg'],
            'min_qty': [50],
            'category': ['ยาสามัญประจำบ้าน'],
            'unit': ['เม็ด'],
            'shelf': ['ชั้น A1'],
            'supplier': ['บริษัท ยาดี จำกัด']
        }
        df_template = pd.DataFrame(template_data)
        
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
            df_template.to_excel(writer, index=False, sheet_name='Products')
        
        st.download_button(
            label="📄 ดาวน์โหลดไฟล์ Template (Excel)",
            data=buffer.getvalue(),
            file_name="import_template.xlsx",
            mime="application/vnd.ms-excel"
        )

        st.markdown("---")
        uploaded_file = st.file_uploader("อัปโหลดไฟล์ Excel สำหรับเพิ่มสินค้า", type=["xlsx"])

        if uploaded_file is not None:
            try:
                uploaded_file.seek(0)
                df_imp = pd.read_excel(uploaded_file)
                
                st.write(f"📊 ตรวจพบข้อมูลทั้งหมด **{len(df_imp)}** รายการ (แสดงตัวอย่าง 50 แถวแรก):")
                st.dataframe(df_imp.head(50).astype(str))
                
                if st.button("ยืนยันการ Import ข้อมูลสินค้าทั้งหมด", type="primary"):
                    try:
                        uploaded_file.seek(0)
                        df_save = pd.read_excel(uploaded_file)
                        
                        df_save.columns = [str(c).strip() for c in df_save.columns]
                        
                        if 'product_code' in df_save.columns and 'name' in df_save.columns:
                            df_save['product_code'] = df_save['product_code'].astype(str).str.strip().str.replace('.0', '', regex=False)
                            
                            if 'barcode' in df_save.columns:
                                df_save['barcode'] = df_save['barcode'].fillna('').astype(str).str.strip().str.replace('.0', '', regex=False)
                            else:
                                df_save['barcode'] = ''
                                
                            if 'min_qty' in df_save.columns:
                                df_save['min_qty'] = pd.to_numeric(df_save['min_qty'], errors='coerce').fillna(10).astype(int)
                            else:
                                df_save['min_qty'] = 10
                                
                            for col in ['category', 'unit', 'shelf', 'supplier']:
                                if col not in df_save.columns:
                                    df_save[col] = ''
                                else:
                                    df_save[col] = df_save[col].fillna('').astype(str).str.strip()
                                    
                            df_save = df_save[df_save['product_code'].notna() & (df_save['product_code'] != '') & (df_save['product_code'] != 'nan')]
                            
                            conn = sqlite3.connect(DB_FILE, timeout=30)
                            df_save.to_sql('products', conn, if_exists='replace', index=False)
                            conn.close()
                            
                            st.success(f"✅ นำเข้าข้อมูลสินค้าเข้าฐานข้อมูลสำเร็จทั้งหมด **{len(df_save)}** รายการ!")
                            st.balloons()
                            st.rerun()
                        else:
                            st.error("❌ ชื่อคอลัมน์ในไฟล์ Excel ไม่ตรงกับโครงสร้างที่กำหนด (ต้องมี 'product_code' และ 'name')")
                            
                    except Exception as e:
                        st.error(f"❌ เกิดข้อผิดพลาดในการบันทึกฐานข้อมูล: {e}")
                        
            except Exception as e:
                st.error(f"❌ เกิดข้อผิดพลาดในการอ่านไฟล์ Excel: {e}")

        st.markdown("---")

        # 1. ดึงข้อมูลสินค้าทั้งหมดจากฐานข้อมูล (แสดงตารางที่มีระบบค้นหา, แบ่งหน้า และปุ่มพิมพ์รายงานครบถ้วน)
        conn = sqlite3.connect(DB_FILE, timeout=30)
        df_prod = pd.read_sql_query("""
            SELECT product_code AS 'รหัสยา',
                barcode AS 'Barcode',
                name AS 'ชื่อยา',
                min_qty AS 'Min',
                category AS 'หมวดหมู่',
                unit AS 'หน่วย',
                shelf AS 'Shelf',
                supplier AS 'Supplier'
            FROM products
        """, conn)
        conn.close()

        if df_prod.empty:
            st.info("ℹ️ ยังไม่มีข้อมูลสินค้าในระบบ กรุณาเพิ่มข้อมูลหรือนำเข้าไฟล์ Excel ")
        else:
            # 2. เพิ่มช่องค้นหาด่วน (Search Bar)
            col_s1, col_s2 = st.columns([3, 1])
            with col_s1:
                search_query = st.text_input("🔍 ค้นหายา (รหัสยา, Barcode, ชื่อยา หรือ หมวดหมู่)", key="search_all_products")
            
            # กรองข้อมูลตามคำค้นหา
            if search_query:
                filtered_df = df_prod[
                    df_prod['รหัสยา'].astype(str).str.contains(search_query, case=False, na=False) |
                    df_prod['Barcode'].astype(str).str.contains(search_query, case=False, na=False) |
                    df_prod['ชื่อยา'].str.contains(search_query, case=False, na=False) |
                    df_prod['หมวดหมู่'].astype(str).str.contains(search_query, case=False, na=False)
                ]
            else:
                filtered_df = df_prod

            # 3. ระบบแบ่งหน้า (Pagination) และปุ่มพิมพ์รายงานทั้งหมด
            total_rows = len(filtered_df)
            
            with col_s2:
                rows_per_page = st.selectbox("แสดงหน้าละ", [10, 20, 50, 100], index=0, key="pagination_rows_prod")
            
            if total_rows > 0:
                total_pages = (total_rows - 1) // rows_per_page + 1
                
                if total_pages > 1:
                    page_number = st.number_input("📄 ไปที่หน้า", min_value=1, max_value=total_pages, value=1, step=1, key="page_num_prod")
                else:
                    page_number = 1
                    
                start_idx = (page_number - 1) * rows_per_page
                end_idx = start_idx + rows_per_page
                paginated_df = filtered_df.iloc[start_idx:end_idx]
                
                st.dataframe(paginated_df, use_container_width=True)
                st.caption(f"แสดงข้อมูลจากรายการที่ {start_idx + 1} ถึง {min(end_idx, total_rows)} จากทั้งหมด {total_rows} รายการ (หน้า {page_number} / {total_pages})")
                
                table_html = filtered_df.to_html(classes='print-table', index=False)

                print_component = f"""
                <style>
                    .print-btn {{
                        background-color: #28a745; color: white; padding: 10px 20px;
                        border: none; border-radius: 6px; font-weight: bold; cursor: pointer; font-size: 15px;
                        box-shadow: 0 2px 4px rgba(0,0,0,0.15); display: inline-flex; align-items: center; gap: 8px;
                    }}
                    .print-btn:hover {{ background-color: #218838; }}
                    .hidden-print-table {{ display: none; }}
                    @media print {{
                        body * {{ visibility: hidden; }}
                        .hidden-print-table, .hidden-print-table * {{ visibility: visible; }}
                        .hidden-print-table {{
                            display: block !important; position: absolute; left: 0; top: 0; width: 100%; background: white;
                        }}
                        .print-table {{
                            width: 100%; border-collapse: collapse; font-family: sans-serif; font-size: 11px;
                        }}
                        .print-table th, .print-table td {{
                            border: 1px solid #ccc; padding: 5px 6px; text-align: left; color: black;
                        }}
                        .print-table th {{
                            background-color: #e9ecef !important; -webkit-print-color-adjust: exact;
                        }}
                    }}
                </style>
                
                <button class="print-btn" onclick="window.print()">
                    🖨️ พิมพ์รายงานข้อมูลสินค้าทั้งหมด ({total_rows} รายการ)
                </button>
                
                <div class="hidden-print-table">
                    <h2 style="text-align:center; font-family: sans-serif; margin-bottom: 5px;">รายงานข้อมูลสินค้าและสต็อกทั้งหมดในระบบ</h2>
                    <p style="text-align:center; font-family: sans-serif; font-size: 12px; color: #555; margin-bottom: 15px;">จำนวนทั้งหมด {total_rows} รายการ</p>
                    {table_html}
                </div>
                """
                st.components.v1.html(print_component, height=70)
            else:
                st.warning("⚠️ ไม่พบข้อมูลยาที่ค้นหา")
            
    # ==========================================
    # แท็บที่ 3: แก้ไข/ลบสินค้า (จำกัดสิทธิ์เฉพาะ Administrator)
    # ==========================================
    with tab3:
        user_role = st.session_state.get('role', 'Staff')

        if user_role == 'Administrator':
            st.subheader("🛠️ แก้ไขหรือลบข้อมูลสินค้า")
            
            conn = sqlite3.connect(DB_FILE, timeout=30)
            df_prod_edit = pd.read_sql_query("SELECT * FROM products", conn)
            conn.close()
            
            if not df_prod_edit.empty:
                search_term = st.text_input("🔍 ค้นหาด้วย รหัสยา, Barcode หรือ ชื่อยา", key="search_term_edit")
                
                if search_term:
                    filtered_df = df_prod_edit[
                        df_prod_edit['product_code'].astype(str).str.contains(search_term, case=False, na=False) |
                        df_prod_edit['barcode'].astype(str).str.contains(search_term, case=False, na=False) |
                        df_prod_edit['name'].str.contains(search_term, case=False, na=False)
                    ]
                else:
                    filtered_df = pd.DataFrame()
                
                if search_term and not filtered_df.empty:
                    if len(filtered_df) == 1:
                        target_prod = filtered_df.iloc[0]
                        st.info(f"🎯 พบสินค้า: **{target_prod['name']}** (รหัส: {target_prod['product_code']})")
                    else:
                        selected_prod_name = st.selectbox("พบหลายรายการที่ใกล้เคียง เลือกตัวที่ต้องการ:", 
                                                    filtered_df['name'].tolist(), key="select_prod_multiple")
                        target_prod = filtered_df[filtered_df['name'] == selected_prod_name].iloc[0]
                    
                    st.session_state['edit_target_code'] = target_prod['product_code']
                    
                    with st.form("edit_form"):
                        st.write(f"กำลังจัดการข้อมูลของ: **{target_prod['name']}** (รหัส: {target_prod['product_code']})")
                        
                        new_name = st.text_input("ชื่อยา", value=str(target_prod['name']), key="edit_name_input")
                        new_barcode = st.text_input("Barcode", value=str(target_prod['barcode']) if pd.notna(target_prod['barcode']) else "", key="edit_barcode_input")
                        new_shelf = st.text_input("ตำแหน่งจัดเก็บ (Shelf)", value=str(target_prod['shelf']) if pd.notna(target_prod['shelf']) else "", key="edit_shelf_input")
                        new_supplier = st.text_input("แหล่งที่ซื้อ (Supplier)", value=str(target_prod['supplier']) if pd.notna(target_prod['supplier']) else "", key="edit_supplier_input")
                        new_min = st.number_input("สต็อกขั้นต่ำ", value=int(target_prod['min_qty']) if pd.notna(target_prod['min_qty']) else 10, min_value=0, key="edit_min_input")
                        
                        col_btn1, col_btn2 = st.columns(2)
                        with col_btn1:
                            submit_update = st.form_submit_button("💾 บันทึกการแก้ไข", type="primary")
                        with col_btn2:
                            confirm_delete = st.checkbox("⚠️ ยืนยันการลบสินค้านี้", key="confirm_del_box")
                            submit_delete = st.form_submit_button("🗑️ ลบสินค้านี้")
                    
                    if submit_update:
                        try:
                            conn = sqlite3.connect(DB_FILE, timeout=30)
                            cursor = conn.cursor()
                            cursor.execute('''
                                UPDATE products 
                                SET name=?, barcode=?, shelf=?, supplier=?, min_qty=? 
                                WHERE product_code=?
                            ''', (new_name.strip(), new_barcode.strip(), new_shelf.strip(), new_supplier.strip(), int(new_min), st.session_state['edit_target_code']))
                            conn.commit()
                            conn.close()
                            st.success(f"✅ แก้ไขข้อมูลของ '{new_name}' เรียบร้อย!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"❌ เกิดข้อผิดพลาดในการบันทึก: {e}")
                    
                    if submit_delete:
                        if confirm_delete:
                            try:
                                conn = sqlite3.connect(DB_FILE, timeout=30)
                                cursor = conn.cursor()
                                cursor.execute('DELETE FROM products WHERE product_code=?', (st.session_state['edit_target_code'],))
                                conn.commit()
                                conn.close()
                                st.warning("⚠️ ลบข้อมูลสินค้าเรียบร้อยแล้ว!")
                                st.rerun()
                            except Exception as e:
                                st.error(f"❌ เกิดข้อผิดพลาดในการลบ: {e}")
                        else:
                            st.error("กรุณาติ๊กช่อง 'ยืนยันการลบ' ก่อนกดปุ่มลบ")

                elif search_term:
                    st.warning("❌ ไม่พบสินค้าที่ค้นหา กรุณาตรวจสอบรหัสยา Barcode หรือชื่อยาอีกครั้ง")
                else:
                    st.info("💡 พิมพ์รหัสยา Barcode หรือชื่อยาในช่องค้นหาด้านบน เพื่อค้นหาและแก้ไขข้อมูล")
            else:
                st.info("ยังไม่มีสินค้าในฐานข้อมูล")

        else:
            st.warning("🔒 เฉพาะผู้ดูแลระบบ (Administrator) เท่านั้นที่มีสิทธิ์ใช้งานฟังก์ชันแก้ไขหรือลบข้อมูลสินค้า")

# ==========================================
# 3. 📥 รับเข้ายา (Stock In)
# ==========================================
elif "📥 รับเข้ายา (Stock In)" in menu:
    st.title("📥 บันทึกรับเข้ายาเข้าสต็อก (Stock In)")
    
    import datetime

    # เพิ่มปุ่มเลือกรูปแบบการรับเข้า
    receive_mode = st.radio(
        "🔀 เลือกรูปแบบการรับเข้าสินค้า", 
        ["📦 รับเข้าจากใบสั่งซื้อ (PO)", "📝 รับเข้าปกติ (คีย์เองทีละรายการ)"],
        horizontal=True
    )
    st.markdown("---")

    # ==========================================
    # โหมดที่ 1: รับเข้าจากใบสั่งซื้อ (PO)
    # ==========================================
    if "📦 รับเข้าจากใบสั่งซื้อ (PO)" in receive_mode:
        try:
            conn = sqlite3.connect(DB_FILE, timeout=30)
            df_pending_po = pd.read_sql_query(
                "SELECT po_number, supplier_name, order_date, grand_total FROM purchase_orders WHERE status = 'รอการส่งมอบ (Pending)'", 
                conn
            )
            conn.close()
        except Exception as e:
            df_pending_po = pd.DataFrame()

        if df_pending_po.empty:
            st.info("ℹ️ ไม่มีใบสั่งซื้อที่รอการส่งมอบ (Pending) ในขณะนี้ ทุกรายการรับสินค้าครบหมดแล้ว")
        else:
            po_choices = df_pending_po.apply(
                lambda r: f"[{r['po_number']}] ผู้จำหน่าย: {r['supplier_name']} (วันที่: {r['order_date']}, ยอดสุทธิ: {r['grand_total']:,.2f} บาท)", 
                axis=1
            ).tolist()

            selected_po_label = st.selectbox("🔍 เลือกเลขที่ PO ที่มาส่งวันนี้", options=po_choices, key="receive_po_select")
            selected_po_number = selected_po_label.split("]")[0].replace("[", "")

            # ดึงข้อมูลรายละเอียด PO
            conn = sqlite3.connect(DB_FILE, timeout=30)
            po_info = pd.read_sql_query(f"SELECT * FROM purchase_orders WHERE po_number = '{selected_po_number}'", conn).iloc[0]
            po_items = pd.read_sql_query(f"SELECT product_code, product_name, qty, price FROM purchase_order_items WHERE po_number = '{selected_po_number}'", conn)
            conn.close()

            st.subheader(f"📋 รายละเอียดใบสั่งซื้อ: {selected_po_number}")
            st.write(f"**ผู้จำหน่าย:** {po_info['supplier_name']} &nbsp;|&nbsp; **วันที่สั่งซื้อ:** {po_info['order_date']} &nbsp;|&nbsp; **ยอดสุทธิ:** {po_info['grand_total']:,.2f} บาท")
            
            st.markdown("##### ✏️ กรอกเลขล็อตและวันหมดอายุสำหรับรายการที่มาส่งจริง:")

            # จัดการ Session State สำหรับเก็บข้อมูลล็อตที่กำลังจะรับจาก PO
            if 'po_receive_data' not in st.session_state or st.session_state.get('active_po_num') != selected_po_number:
                st.session_state['active_po_num'] = selected_po_number
                st.session_state['po_receive_data'] = []
                for _, row in po_items.iterrows():
                    st.session_state['po_receive_data'].append({
                        'product_code': row['product_code'],
                        'product_name': row['product_name'],
                        'qty': int(row['qty']),
                        'price': float(row['price']),
                        'lot': '',
                        'exp_date': datetime.date.today()
                    })

            # วนลูปแสดงฟอร์มกรอก Lot และ Exp Date สำหรับแต่ละสินค้าใน PO
            for idx, item in enumerate(st.session_state['po_receive_data']):
                st.markdown(f"**{idx+1}. {item['product_name']}** (รหัส: `{item['product_code']}` | จำนวนสั่ง: **{item['qty']}**)")
                c1, c2, c3 = st.columns([2, 1.5, 1.5])
                with c1:
                    lot_input = st.text_input("เลขล็อต (Lot No.)", value=item['lot'], key=f"po_lot_{idx}")
                    st.session_state['po_receive_data'][idx]['lot'] = lot_input
                with c2:
                    qty_input = st.number_input("จำนวนรับจริง", min_value=1, value=item['qty'], key=f"po_qty_{idx}")
                    st.session_state['po_receive_data'][idx]['qty'] = qty_input
                with c3:
                    exp_input = st.date_input("วันหมดอายุ (EXP)", value=item['exp_date'], key=f"po_exp_{idx}")
                    st.session_state['po_receive_data'][idx]['exp_date'] = exp_input
                st.markdown("---")

            if st.button("✅ ยืนยันรับเข้าสต็อกและเปลี่ยนสถานะ PO เป็นเสร็จสิ้น", type="primary", use_container_width=True):
                # ตรวจสอบว่ากรอกเลขล็อตครบทุกรายการไหม
                valid = all(item['lot'].strip() for item in st.session_state['po_receive_data'])
                
                if not valid:
                    st.warning("⚠️ กรุณากรอกเลขล็อต (Lot No.) ให้ครบทุกรายการก่อนกดยืนยัน")
                else:
                    try:
                        conn = sqlite3.connect(DB_FILE, timeout=30)
                        cursor = conn.cursor()
                        today_str = datetime.date.today().strftime('%Y-%m-%d')

                        for item in st.session_state['po_receive_data']:
                            p_code = item['product_code']
                            lot_no = item['lot']
                            r_qty = item['qty']
                            r_cost = item['price']
                            exp_d = item['exp_date']
                            sup_name = po_info['supplier_name']

                            # 1. บันทึกลงตาราง stock_lots
                            cursor.execute('''
                                INSERT INTO stock_lots (product_id, lot_number, qty_initial, qty_remaining, expiry_date, receive_date, supplier, cost, invoice_no)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ''', (str(p_code), lot_no, r_qty, r_qty, exp_d, today_str, sup_name, r_cost, selected_po_number))

                            # 2. บันทึกลงตาราง stock_movement
                            cursor.execute('''
                                INSERT INTO stock_movement (movement_date, product_id, lot_number, type, qty, note)
                                VALUES (?, ?, ?, 'STOCK_IN', ?, ?)
                            ''', (today_str, str(p_code), lot_no, r_qty, f"รับเข้าจากใบสั่งซื้อ PO: {selected_po_number}"))

                        # 3. อัปเดตสถานะ PO เป็น Completed
                        cursor.execute("UPDATE purchase_orders SET status = 'รับสินค้าครบแล้ว (Completed)' WHERE po_number = ?", (selected_po_number,))

                        conn.commit()
                        conn.close()

                        st.success(f"🎉 รับสินค้าตามใบสั่งซื้อ {selected_po_number} เข้าคลังสำเร็จและอัปเดตสถานะ PO เรียบร้อยแล้ว")
                        st.balloons()
                        if 'po_receive_data' in st.session_state:
                            del st.session_state['po_receive_data']
                        st.rerun()

                    except Exception as e:
                        conn.rollback()
                        conn.close()
                        st.error(f"❌ เกิดข้อผิดพลาดในการบันทึก: {e}")

    # ==========================================
    # โหมดที่ 2: รับเข้าปกติ (คีย์เองทีละรายการ)
    # ==========================================
    else:
        # 1. ดึงข้อมูลสินค้าและ Supplier จากฐานข้อมูล
        conn = sqlite3.connect(DB_FILE, timeout=30)
        products_df = pd.read_sql_query("SELECT rowid AS product_id, product_code, barcode, name, unit FROM products", conn)
        df_sup = pd.read_sql_query("SELECT supplier_name FROM suppliers", conn)
        conn.close() 
        
        supplier_options = df_sup['supplier_name'].tolist() if not df_sup.empty else []

        if products_df.empty:
            st.warning("⚠️ ยังไม่มีข้อมูลยาในระบบ กรุณาเพิ่มข้อมูลสินค้าในเมนู 'จัดการสินค้า & Import'")
        else:
            prod_options = [f"[{row['barcode']}] {row['product_code']} - {row['name']} ({row['unit']})" for index, row in products_df.iterrows()]

            st.subheader("➕ บันทึกรับเข้ายาเข้าสต็อก (หลายรายการ)")

            if 'stock_in_items' not in st.session_state:
                st.session_state['stock_in_items'] = [
                    {"prod": prod_options[0] if prod_options else "", "lot": "", "qty": 1, "cost": 0.0, "exp_date": datetime.date.today()}
                ]

            col_action1, col_action2 = st.columns([1, 1])
            with col_action1:
                if st.button("➕ เพิ่มแถวรับเข้า"):
                    st.session_state['stock_in_items'].append(
                        {"prod": prod_options[0] if prod_options else "", "lot": "", "qty": 1, "cost": 0.0, "exp_date": datetime.date.today()}
                    )
                    st.rerun()

            with col_action2:
                if st.button("🗑️ ล้างรายการทั้งหมด"):
                    st.session_state['stock_in_items'] = []
                    if 'clear_widget_keys' in globals():
                        clear_widget_keys("in_")
                    st.rerun()

            st.markdown("---")

            if not st.session_state['stock_in_items']:
                st.info("ℹ️ ยังไม่มีรายการ กรุณากดปุ่ม '➕ เพิ่มแถวรับเข้า' ด้านบนเพื่อเริ่มบันทึกยา")
            else:
                items_to_remove = []
                
                for i, item in enumerate(st.session_state['stock_in_items']):
                    st.markdown(f"**รายการที่ #{i+1}**")
                    col1, col2, col3, col4, col5, col6 = st.columns([2, 1.3, 0.9, 1, 1.3, 0.4])
                    
                    with col1:
                        current_prod = item.get('prod', '')
                        default_idx = prod_options.index(current_prod) if current_prod in prod_options else 0
                        selected_prod = st.selectbox("เลือกยา", prod_options, index=default_idx, key=f"prod_{i}")
                        st.session_state['stock_in_items'][i]['prod'] = selected_prod
                        
                    with col2:
                        lot_val = st.text_input("เลขล็อต", value=item.get('lot', ''), key=f"lot_{i}")
                        st.session_state['stock_in_items'][i]['lot'] = lot_val
                        
                    with col3:
                        qty_val = st.number_input("จำนวน", min_value=1, value=int(item.get('qty', 1)), key=f"qty_{i}")
                        st.session_state['stock_in_items'][i]['qty'] = qty_val

                    with col4:
                        cost_val = st.number_input("ราคาต้นทุน", min_value=0.0, step=0.25, value=float(item.get('cost', 0.0)), key=f"cost_{i}")
                        st.session_state['stock_in_items'][i]['cost'] = cost_val
                        
                    with col5:
                        exp_val = st.date_input("วันหมดอายุ", value=item.get('exp_date', datetime.date.today()), key=f"exp_{i}")
                        st.session_state['stock_in_items'][i]['exp_date'] = exp_val
                        
                    with col6:
                        st.write("")
                        st.write("")
                        if st.button("❌", key=f"del_{i}"):
                            items_to_remove.append(i)    
                
                if items_to_remove:
                    for idx in sorted(items_to_remove, reverse=True):
                        st.session_state['stock_in_items'].pop(idx)
                    st.rerun()

                st.markdown("---")
                col_inv1, col_inv2 = st.columns([2, 2])
                with col_inv1:
                    invoice_no_input = st.text_input("📄 เลขที่ใบรับเข้า / Invoice No.", value="", placeholder="เช่น INV-2026-001", key="input_invoice_no")
                with col_inv2:
                    default_supplier = st.selectbox(
                        "🏢 แหล่งที่ซื้อ (Supplier)",
                        options=supplier_options if supplier_options else ["ไม่มีข้อมูล Supplier"],
                        key="input_global_supplier",
                    )

                if st.button("💾 บันทึกรับเข้าทั้งหมดลงระบบ", type="primary"):
                    today = datetime.date.today().strftime('%Y-%m-%d')
                    
                    conn = sqlite3.connect(DB_FILE, timeout=30)
                    cursor = conn.cursor()
                    
                    success_count = 0
                    try:
                        for item in st.session_state['stock_in_items']:
                            if not item['lot'].strip():
                                continue 
                                
                            selected_text = item['prod']
                            matched_row = products_df[products_df.apply(lambda r: f"[{r['barcode']}] {r['product_code']} - {r['name']} ({r['unit']})" == selected_text, axis=1)]
                            
                            if not matched_row.empty:
                                prod_code = matched_row.iloc[0]['product_code']
                                item_cost = float(item.get('cost', 0.0))
                                item_supplier = default_supplier if default_supplier else "-"
                                
                                cursor.execute('''
                                    INSERT INTO stock_lots (product_id, lot_number, qty_initial, qty_remaining, expiry_date, receive_date, supplier, cost, invoice_no)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                                ''', (str(prod_code), item['lot'], int(item['qty']), int(item['qty']), item['exp_date'], today, item_supplier, item_cost, invoice_no_input))
                                
                                cursor.execute('''
                                    INSERT INTO stock_movement (movement_date, product_id, lot_number, type, qty, note)
                                    VALUES (?, ?, ?, 'STOCK_IN', ?, ?)
                                ''', (today, str(prod_code), item['lot'], int(item['qty']), f"รับเข้ายาเข้าสต็อก (ใบรับเข้า: {invoice_no_input})"))
                                
                                success_count += 1
                        
                        conn.commit()
                        
                        if success_count > 0:
                            st.success(f"🎉 บันทึกรับเข้าสำเร็จทั้งหมด {success_count} รายการ!")
                            st.session_state['stock_in_items'] = [
                                {"prod": prod_options[0] if prod_options else "", "lot": "", "qty": 1, "cost": 0.0, "exp_date": datetime.date.today()}
                            ]
                            st.rerun()
                        else:
                            st.warning("⚠️ กรุณากรอกเลขล็อตให้ครบถ้วนอย่างน้อย 1 รายการก่อนบันทึก")
                            
                    except Exception as e:
                        conn.rollback()
                        st.error(f"❌ เกิดข้อผิดพลาดในการบันทึก: {e}")
                    finally:
                        conn.close()

    # ==========================================
    # ส่วนแสดงรายงานล็อตยารับเข้าล่าสุด (ใช้ร่วมกันทั้ง 2 โหมด)
    # ==========================================
    st.markdown("---")
    st.subheader("📑 รายงานล็อตยารับเข้าล่าสุด")
    
    col_f1, col_f2, col_f3 = st.columns(3)
    with col_f1:
        search_invoice = st.text_input("🔍 ค้นหาด้วยเลขที่ใบรับเข้า / PO", placeholder="เช่น INV-2026-001 หรือ PO...", key="search_inv_input")
    with col_f2:
        start_date = st.date_input("ตั้งแต่วันที่", value=None, key="in_start_date")
    with col_f3:
        end_date = st.date_input("ถึงวันที่", value=None, key="in_end_date")

    if not search_invoice.strip() and not start_date and not end_date:
        st.info("ℹ️ กรุณากรอก 'เลขที่ใบรับเข้า' หรือเลือก 'ช่วงวันที่' เพื่อค้นหารายงาน")
    else:
        c_conn = sqlite3.connect(DB_FILE, timeout=30)
        
        base_query = '''
            SELECT l.receive_date AS 'วันที่รับเข้า', 
                COALESCE(l.invoice_no, '-') AS 'เลขที่ใบรับเข้า', 
                p.product_code AS 'รหัสยา', 
                p.name AS 'ชื่อยา', 
                l.lot_number AS 'เลขล็อค', 
                COALESCE(l.supplier, '-') AS 'แหล่งซื้อ', 
                COALESCE(l.cost, 0.0) AS 'ต้นทุน', 
                l.qty_initial AS 'จำนวนรับ', 
                l.qty_remaining AS 'คงเหลือ', 
                p.unit AS 'หน่วย', 
                l.expiry_date AS 'วันหมดอายุ'
            FROM stock_lots l 
            JOIN products p ON l.product_id = p.product_code
            WHERE 1=1
        '''
        params = []

        if start_date and end_date:
            base_query += " AND l.receive_date BETWEEN ? AND ?"
            params.extend([start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d')])
        elif start_date:
            base_query += " AND l.receive_date >= ?"
            params.append(start_date.strftime('%Y-%m-%d'))
        elif end_date:
            base_query += " AND l.receive_date <= ?"
            params.append(end_date.strftime('%Y-%m-%d'))

        if search_invoice.strip():
            base_query += " AND l.invoice_no LIKE ?"
            params.append(f"%{search_invoice.strip()}%")

        base_query += " ORDER BY l.rowid DESC LIMIT 100"

        df_recent_lots = pd.read_sql_query(base_query, c_conn, params=tuple(params))
        c_conn.close()
        
        if not df_recent_lots.empty:
            st.dataframe(df_recent_lots, use_container_width=True)
            st.caption(f"พบข้อมูลทั้งหมด {len(df_recent_lots)} รายการ")
            
            st.markdown("---")
            
            table_html = df_recent_lots.to_html(classes='print-table', index=False)
            display_inv_text = search_invoice.strip() if search_invoice.strip() else "รายงานตามช่วงวันที่เลือก"
            
            print_component = f"""
            <style>
                .print-btn {{
                    background-color: #28a745; color: white; padding: 10px 20px;
                    border: none; border-radius: 6px; font-weight: bold; cursor: pointer; font-size: 15px;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.15); display: inline-flex; align-items: center; gap: 8px;
                }}
                .print-btn:hover {{ background-color: #218838; }}
                .hidden-print-table {{ display: none; }}
                
                @media print {{
                    body * {{ visibility: hidden; }}
                    .hidden-print-table, .hidden-print-table * {{ visibility: visible; }}
                    .hidden-print-table {{
                        display: block !important; position: absolute; left: 0; top: 0; width: 100%; background: white; padding: 20px;
                    }}
                    .print-table {{
                        width: 100%; border-collapse: collapse; font-family: sans-serif; font-size: 11px; margin-top: 15px;
                    }}
                    .print-table th, .print-table td {{
                        border: 1px solid #ccc; padding: 6px; text-align: left; color: black;
                    }}
                    .print-table th {{
                        background-color: #e9ecef !important; -webkit-print-color-adjust: exact;
                    }}
                    .signature-section {{
                        margin-top: 50px; display: flex; justify-content: flex-end; font-family: sans-serif; font-size: 13px;
                    }}
                    .signature-box {{
                        text-align: center; width: 250px;
                    }}
                }}
            </style>
            
            <button class="print-btn" onclick="window.print()">
                🖨️ พิมพ์รายงานรับเข้า ({len(df_recent_lots)} รายการ)
            </button>
            
            <div class="hidden-print-table">
                <h2 style="text-align:center; font-family: sans-serif; margin-bottom: 5px;">ใบรายงานรับเข้ายาและเวชภัณฑ์เข้าสต็อก</h2>
                <p style="text-align:center; font-family: sans-serif; font-size: 13px; color: #333; margin-bottom: 20px;">
                    <b>เงื่อนไขการค้นหา / เลขที่ใบรับเข้า:</b> {display_inv_text} &nbsp;|&nbsp; <b>วันที่พิมพ์รายงาน:</b> {datetime.date.today().strftime('%d/%m/%Y')}
                </p>
                {table_html}
                
                <div class="signature-section">
                    <div class="signature-box">
                        <p>ลงชื่อ......................................................ผู้ตรวจรับเข้า</p>
                        <p>(..................................................................)</p>
                        <p>วันที่ ______/______/______</p>
                    </div>
                </div>
            </div>
            """
            st.components.v1.html(print_component, height=75)
        else:
            st.warning("⚠️ ไม่พบรายการรับเข้ายาตามเงื่อนไขที่ค้นหา")

# ==========================================
# 4. 📤 เบิกจ่ายยาตามหลัก FEFO (First Expired, First Out)
# ==========================================
elif "📤 เบิกออกยา (Stock Out / FEFO)" in menu:
    st.title("📤 เบิกจ่ายยาตามหลัก FEFO (First Expired, First Out)")
    
    # สร้างตารางเก็บบันทึกประวัติการเบิกจ่าย พร้อมเพิ่มคอลัมน์ issue_no (อัปเกรดอัตโนมัติถ้ายังไม่มี)
    init_conn = sqlite3.connect(DB_FILE, timeout=30)
    init_cursor = init_conn.cursor()
    init_cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_out_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            lot_number TEXT,
            qty_out INTEGER,
            note TEXT,
            out_date TEXT
        )
    ''')
    try:
        init_cursor.execute('ALTER TABLE stock_out_logs ADD COLUMN issue_no TEXT')
    except sqlite3.OperationalError:
        pass # ถ้ามีคอลัมน์อยู่แล้วให้ข้าม
    init_conn.commit()
    init_conn.close()
    
    # 📌 ฟังก์ชันรันเลขที่ใบเบิกอัตโนมัติ (Auto Run Issue No.)
    def generate_issue_no():
        today_code = datetime.date.today().strftime('%Y%m%d')
        today_date_str = datetime.date.today().strftime('%Y-%m-%d')
        conn_gen = sqlite3.connect(DB_FILE, timeout=30)
        cursor_gen = conn_gen.cursor()
        cursor_gen.execute("SELECT COUNT(DISTINCT issue_no) FROM stock_out_logs WHERE out_date = ?", (today_date_str,))
        res = cursor_gen.fetchone()
        count = (res[0] if res and res[0] is not None else 0) + 1
        conn_gen.close()
        return f"ISS-{today_code}-{count:03d}"

    auto_issue_no = generate_issue_no()
    st.info(f"📌 เลขที่ใบเบิกออกปัจจุบัน (Auto Run): **{auto_issue_no}**")
    
    # 1. ดึงข้อมูลสินค้าที่มีสต็อกเหลืออยู่จริงในระบบ
    conn = sqlite3.connect(DB_FILE, timeout=30)
    products_with_stock = pd.read_sql_query('''
        SELECT DISTINCT p.rowid AS product_id, p.product_code, p.barcode, p.name, p.unit 
        FROM products p 
        JOIN stock_lots l ON p.rowid = l.product_id 
        WHERE l.qty_remaining > 0
    ''', conn)
    conn.close()
    
    if products_with_stock.empty:
        st.warning("⚠️ ยังไม่มีสินค้าที่มีสต็อกคงเหลือในระบบ กรุณารับเข้ายา (Stock In)")
    else:
        prod_options_out = [f"[{row['barcode']}] {row['product_code']} - {row['name']} ({row['unit']})" for index, row in products_with_stock.iterrows()]

        import datetime
        import uuid

        # 2. กำหนดค่าเริ่มต้น Session State
        if 'stock_out_items' not in st.session_state:
            st.session_state['stock_out_items'] = []
        if 'keep_out_report' not in st.session_state:
            st.session_state['keep_out_report'] = False

        # 3. ปุ่มเพิ่มแถวเบิก และ ล้างรายการ
        col_o1, col_o2 = st.columns([1, 1])
        with col_o1:
            if st.button("➕ เพิ่มรายการเบิกจ่าย", key="btn_add_stock_out"):
                st.session_state['stock_out_items'].append(
                    {"id": str(uuid.uuid4()), "prod": prod_options_out[0] if prod_options_out else "", "qty": 1, "note": "จ่ายยาให้ผู้ป่วย"}
                )
                st.session_state['keep_out_report'] = True # สั่งให้เปิดโชว์รายงานเมื่อมีการกดเพิ่มรายการ
                st.rerun()

        with col_o2:
            if st.button("🗑️ ล้างรายการเบิกทั้งหมด", key="btn_clear_stock_out"):
                clear_widget_keys("out_") 
                st.session_state['stock_out_items'] = []
                st.session_state['keep_out_report'] = False # ซ่อนรายงานเมื่อล้างทั้งหมด
                st.rerun()

        st.markdown("---")

        # 4. เช็กว่าถ้ายังไม่มีรายการ ให้แสดงกล่องข้อความแนะนำ
        if not st.session_state['stock_out_items']:
            st.info("ℹ️ ยังไม่มีรายการ กรุณากดปุ่ม '➕ เพิ่มรายการเบิกจ่าย' ด้านบนเพื่อเริ่มเบิกยา")
        else:
            items_to_remove_out = []

            for i, item in enumerate(st.session_state['stock_out_items']):
                row_id = item['id'] 
                
                prod_key = f"out_prod_{row_id}"
                qty_key = f"out_qty_{row_id}"
                note_key = f"out_note_{row_id}"
                
                if prod_key not in st.session_state:
                    st.session_state[prod_key] = item['prod'] if item['prod'] in prod_options_out else (prod_options_out[0] if prod_options_out else "")
                if qty_key not in st.session_state:
                    st.session_state[qty_key] = int(item['qty'])
                if note_key not in st.session_state:
                    st.session_state[note_key] = item['note']

                st.markdown(f"**รายการเบิกที่ #{i+1}**")
                col1, col2, col3, col4 = st.columns([2.5, 1, 2, 0.5])
                
                with col1:
                    selected_prod = st.selectbox(
                        "เลือกยาที่ต้องการเบิก", prod_options_out,
                        index=prod_options_out.index(st.session_state[prod_key]) if st.session_state[prod_key] in prod_options_out else 0,
                        key=prod_key
                    )
                    st.session_state['stock_out_items'][i]['prod'] = selected_prod

                with col2:
                    selected_qty = st.number_input(
                        "จำนวนที่เบิก", min_value=1,
                        value=st.session_state[qty_key],
                        key=qty_key
                    )
                    st.session_state['stock_out_items'][i]['qty'] = selected_qty

                with col3:
                    selected_note = st.text_input(
                        "หมายเหตุการเบิก",
                        value=st.session_state[note_key],
                        key=note_key
                    )
                    st.session_state['stock_out_items'][i]['note'] = selected_note

                with col4:
                    st.write("")
                    st.write("")
                    if st.button("❌", key=f"out_del_{row_id}", help="ลบรายการนี้"):
                        items_to_remove_out.append(i)

                current_prod_str = st.session_state['stock_out_items'][i]['prod']
                m_curr = products_with_stock[products_with_stock.apply(lambda r: f"[{r['barcode']}] {r['product_code']} - {r['name']} ({r['unit']})" == current_prod_str, axis=1)]
                if not m_curr.empty:
                    c_pid = m_curr.iloc[0]['product_id']
                    prev_conn = sqlite3.connect(DB_FILE, timeout=30)
                    df_prev_lots = pd.read_sql_query('''
                        SELECT lot_number AS 'เลขล็อต', qty_remaining AS 'คงเหลือ', expiry_date AS 'วันหมดอายุ'
                        FROM stock_lots
                        WHERE product_id = ? AND qty_remaining > 0
                        ORDER BY expiry_date ASC
                    ''', prev_conn, params=(int(c_pid),))
                    prev_conn.close()
                    
                    if not df_prev_lots.empty:
                        with st.expander(f"📦 ดูลำดับการตัดล็อต FEFO ของรายการที่ #{i+1} ({m_curr.iloc[0]['name']})"):
                            st.dataframe(df_prev_lots, use_container_width=True)

            if items_to_remove_out:
                for idx in sorted(items_to_remove_out, reverse=True):
                    removed_item = st.session_state['stock_out_items'].pop(idx)
                    r_id = removed_item['id']
                    for k in [f"out_prod_{r_id}", f"out_qty_{r_id}", f"out_note_{r_id}"]:
                        if k in st.session_state:
                            del st.session_state[k]
                st.rerun()

            st.markdown("---")

            # 5. ปุ่มยืนยันการเบิกจ่ายตามหลัก FEFO บันทึกพร้อมเลขที่ใบเบิกอัตโนมัติ
            if st.button("🚀 ยืนยันการเบิกจ่ายตามหลัก FEFO", type="primary"):
                today_str = datetime.date.today().strftime('%Y-%m-%d')
                
                out_conn = sqlite3.connect(DB_FILE, timeout=30)
                out_cursor = out_conn.cursor()
                
                success_transactions = 0
                error_messages = []
                
                for item in st.session_state['stock_out_items']:
                    target_prod_str = item['prod']
                    required_qty = int(item['qty'])
                    note_text = item['note']
                    
                    m_row = products_with_stock[products_with_stock.apply(lambda r: f"[{r['barcode']}] {r['product_code']} - {r['name']} ({r['unit']})" == target_prod_str, axis=1)]
                    if m_row.empty:
                        continue
                    
                    p_id = int(m_row.iloc[0]['product_id'])
                    p_name = m_row.iloc[0]['name']
                    
                    out_cursor.execute('''
                        SELECT lot_id, lot_number, qty_remaining, expiry_date 
                        FROM stock_lots 
                        WHERE product_id = ? AND qty_remaining > 0 
                        ORDER BY expiry_date ASC
                    ''', (p_id,))
                    lots = out_cursor.fetchall()
                    
                    total_available = sum([lot[2] for lot in lots])
                    if total_available < required_qty:
                        error_messages.append(f"ยา {p_name} สต็อกไม่พอ (ต้องการ {required_qty}, มีในระบบ {total_available})")
                        continue
                    
                    qty_to_deduct = required_qty
                    for lot_id, lot_number, qty_rem, exp_date in lots:
                        if qty_to_deduct <= 0:
                            break
                        
                        if qty_rem >= qty_to_deduct:
                            deduct_amt = qty_to_deduct
                            new_rem = qty_rem - deduct_amt
                            out_cursor.execute('UPDATE stock_lots SET qty_remaining = ? WHERE lot_id = ?', (new_rem, lot_id))
                            
                            out_cursor.execute('''
                                INSERT INTO stock_out_logs (product_id, lot_number, qty_out, note, out_date, issue_no)
                                VALUES (?, ?, ?, ?, ?, ?)
                            ''', (p_id, lot_number, deduct_amt, note_text, today_str, auto_issue_no))
                            
                            out_cursor.execute('''
                                INSERT INTO stock_movement (product_id, lot_id, lot_number, type, qty, movement_date, note)
                                VALUES (?, ?, ?, 'STOCK_OUT', ?, ?, ?)
                            ''', (p_id, lot_id, lot_number, deduct_amt, today_str, note_text))
                            
                            qty_to_deduct = 0
                        else:
                            deduct_amt = qty_rem
                            qty_to_deduct -= deduct_amt
                            out_cursor.execute('UPDATE stock_lots SET qty_remaining = 0 WHERE lot_id = ?', (lot_id,))
                            
                            out_cursor.execute('''
                                INSERT INTO stock_out_logs (product_id, lot_number, qty_out, note, out_date, issue_no)
                                VALUES (?, ?, ?, ?, ?, ?)
                            ''', (p_id, lot_number, deduct_amt, note_text, today_str, auto_issue_no))
                            
                            out_cursor.execute('''
                                INSERT INTO stock_movement (product_id, lot_id, lot_number, type, qty, movement_date, note)
                                VALUES (?, ?, ?, 'STOCK_OUT', ?, ?, ?)
                            ''', (p_id, lot_id, lot_number, deduct_amt, today_str, note_text))
                    
                    success_transactions += 1
                
                out_conn.commit()
                out_conn.close()
                
                if error_messages:
                    for err in error_messages:
                        st.error(f"❌ {err}")
                
                if success_transactions > 0:
                    st.success(f"✅ เบิกจ่ายยาสำเร็จทั้งหมด {success_transactions} รายการ เลขที่ใบเบิก: {auto_issue_no}")
                    clear_widget_keys("out_")
                    st.session_state['stock_out_items'] = []
                    st.session_state['keep_out_report'] = True # บันทึกสำเร็จแล้ว ล็อคให้ตารางรายงานยังคงแสดงผลอยู่ต่อเนื่อง
                    st.rerun()

    # ==========================================
    # 6. 📑 รายงานประวัติการเบิกจ่ายล่าสุด (ควบคุมการแสดงผลด้วยเงื่อนไขอัจฉริยะ)
    # ==========================================
    current_search = st.session_state.get("search_issue_input", "")
    current_start = st.session_state.get("issue_start_date", None)
    current_end = st.session_state.get("issue_end_date", None)
    
    # เงื่อนไขการโชว์ตาราง: จะโชว์ก็ต่อเมื่อ มีการกดเพิ่มรายการแล้ว, หรือเพิ่งกดบันทึกสำเร็จ, หรือกำลังพิมพ์ค้นหาอยู่
    if len(st.session_state.get('stock_out_items', [])) > 0 or st.session_state.get('keep_out_report', False) or bool(current_search.strip()) or current_start is not None or current_end is not None:
        st.markdown("---")
        st.subheader("📑 รายงานประวัติการเบิกจ่ายล่าสุด (ตามหลัก FEFO)")
        
        col_s1, col_s2, col_s3 = st.columns(3)
        with col_s1:
            search_issue_no = st.text_input("🔍 ค้นหาด้วยเลขที่ใบเบิกออก", placeholder="เช่น ISS-20260819-001", key="search_issue_input")
        with col_s2:
            issue_start_date = st.date_input("ตั้งแต่วันที่", value=None, key="issue_start_date")
        with col_s3:
            issue_end_date = st.date_input("ถึงวันที่", value=None, key="issue_end_date")

        if not search_issue_no.strip() and not issue_start_date and not issue_end_date:
            st.info("ℹ️ กรุณากรอก 'เลขที่ใบเบิกออก' หรือเลือก 'ช่วงวันที่' เพื่อค้นหารายงานประวัติการเบิกจ่าย")
        else:
            hist_conn = sqlite3.connect(DB_FILE, timeout=30)
            
            base_issue_query = '''
                SELECT o.out_date AS 'วันที่เบิก',
                       COALESCE(o.issue_no, '-') AS 'เลขที่ใบเบิกออก',
                       p.product_code AS 'รหัสยา',
                       p.barcode AS 'Barcode',
                       p.name AS 'ชื่อยา',
                       o.lot_number AS 'เลขล็อคที่ตัด',
                       o.qty_out AS 'จำนวนที่เบิก',
                       p.unit AS 'หน่วย',
                       o.note AS 'หมายเหตุ'
                FROM stock_out_logs o
                JOIN products p ON o.product_id = p.rowid
                WHERE 1=1
            '''
            issue_params = []

            if issue_start_date and issue_end_date:
                base_issue_query += " AND o.out_date BETWEEN ? AND ?"
                issue_params.extend([issue_start_date.strftime('%Y-%m-%d'), issue_end_date.strftime('%Y-%m-%d')])
            elif issue_start_date:
                base_issue_query += " AND o.out_date >= ?"
                issue_params.append(issue_start_date.strftime('%Y-%m-%d'))
            elif issue_end_date:
                base_issue_query += " AND o.out_date <= ?"
                issue_params.append(issue_end_date.strftime('%Y-%m-%d'))

            if search_issue_no.strip():
                base_issue_query += " AND o.issue_no LIKE ?"
                issue_params.append(f"%{search_issue_no.strip()}%")

            base_issue_query += " ORDER BY o.log_id DESC LIMIT 100"

            df_history = pd.read_sql_query(base_issue_query, hist_conn, params=tuple(issue_params))
            hist_conn.close()
            
            if not df_history.empty:
                st.dataframe(df_history, use_container_width=True)
                st.caption(f"พบข้อมูลประวัติการเบิกทั้งหมด {len(df_history)} รายการ")
                
                st.markdown("---")
                
                table_issue_html = df_history.to_html(classes='print-table', index=False)
                display_issue_text = search_issue_no.strip() if search_issue_no.strip() else "รายงานตามช่วงวันที่เลือก"
                
                print_issue_component = f"""
                <style>
                    .print-btn {{
                        background-color: #28a745; color: white; padding: 10px 20px;
                        border: none; border-radius: 6px; font-weight: bold; cursor: pointer; font-size: 15px;
                        box-shadow: 0 2px 4px rgba(0,0,0,0.15); display: inline-flex; align-items: center; gap: 8px;
                    }}
                    .print-btn:hover {{ background-color: #218838; }}
                    .hidden-print-table {{ display: none; }}
                    
                    @media print {{
                        body * {{ visibility: hidden; }}
                        .hidden-print-table, .hidden-print-table * {{ visibility: visible; }}
                        .hidden-print-table {{
                            display: block !important; position: absolute; left: 0; top: 0; width: 100%; background: white; padding: 20px;
                        }}
                        .print-table {{
                            width: 100%; border-collapse: collapse; font-family: sans-serif; font-size: 11px; margin-top: 15px;
                        }}
                        .print-table th, .print-table td {{
                            border: 1px solid #ccc; padding: 6px; text-align: left; color: black;
                        }}
                        .print-table th {{
                            background-color: #e9ecef !important; -webkit-print-color-adjust: exact;
                        }}
                        .signature-section {{
                            margin-top: 50px; display: flex; justify-content: flex-end; font-family: sans-serif; font-size: 13px;
                        }}
                        .signature-box {{
                            text-align: center; width: 250px;
                        }}
                    }}
                </style>
                
                <button class="print-btn" onclick="window.print()">
                    🖨️ พิมพ์รายงานเบิกจ่าย ({len(df_history)} รายการ)
                </button>
                
                <div class="hidden-print-table">
                    <h2 style="text-align:center; font-family: sans-serif; margin-bottom: 5px;">ใบรายงานประวัติการเบิกจ่ายยาและเวชภัณฑ์ (ตามหลัก FEFO)</h2>
                    <p style="text-align:center; font-family: sans-serif; font-size: 13px; color: #333; margin-bottom: 20px;">
                        <b>เงื่อนไขการค้นหา / เลขที่ใบเบิกออก:</b> {display_issue_text} &nbsp;|&nbsp; <b>วันที่พิมพ์รายงาน:</b> {datetime.date.today().strftime('%d/%m/%Y')}
                    </p>
                    {table_issue_html}
                    
                    <div class="signature-section">
                        <div class="signature-box">
                            <p>ลงชื่อ......................................................ผู้เบิกออก</p>
                            <p>(..................................................................)</p>
                            <p>วันที่ ______/______/______</p>
                        </div>
                    </div>
                </div>
                """
                st.components.v1.html(print_issue_component, height=75)
            else:
                st.warning("⚠️ ไม่พบประวัติการเบิกจ่ายยาตามเงื่อนไขที่ค้นหา")

# ==========================================
# 5. 🔧 ปรับปรุงสต็อกสินค้า (Stock Adjustment) - ปลดล็อกไม่ต้องใส่รหัสผ่าน
# ==========================================
elif "⚙️ ปรับปรุงสต็อก (Adjust Stock)" in menu:
    st.title("🔧 ปรับปรุงสต็อกสินค้า (Stock Adjustment)")
    
    import datetime
    
    # สร้างหรืออัปเดตตาราง stock_adjustment_logs ให้รองรับฟิลด์ใหม่ครบถ้วนอัตโนมัติ
    init_conn = sqlite3.connect(DB_FILE, timeout=30)
    init_cursor = init_conn.cursor()
    init_cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_adjustment_logs (
            adj_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            lot_number TEXT,
            old_qty INTEGER,
            new_qty INTEGER,
            diff_qty INTEGER,
            note TEXT,
            adj_date TEXT
        )
    ''')
    
    # เช็กและเติมคอลัมน์ที่อาจขาดหายไปในตารางเก่า ป้องกัน Error
    init_cursor.execute("PRAGMA table_info(stock_adjustment_logs)")
    existing_columns = [col[1] for col in init_cursor.fetchall()]
    
    if 'diff_qty' not in existing_columns:
        init_cursor.execute("ALTER TABLE stock_adjustment_logs ADD COLUMN diff_qty INTEGER DEFAULT 0")
    if 'old_qty' not in existing_columns:
        init_cursor.execute("ALTER TABLE stock_adjustment_logs ADD COLUMN old_qty INTEGER DEFAULT 0")
    if 'new_qty' not in existing_columns:
        init_cursor.execute("ALTER TABLE stock_adjustment_logs ADD COLUMN new_qty INTEGER DEFAULT 0")
    if 'note' not in existing_columns:
        init_cursor.execute("ALTER TABLE stock_adjustment_logs ADD COLUMN note TEXT DEFAULT ''")
    if 'adj_date' not in existing_columns:
        init_cursor.execute("ALTER TABLE stock_adjustment_logs ADD COLUMN adj_date TEXT DEFAULT ''")
         
    init_conn.commit()
    init_conn.close()
    
    # 1. ช่องค้นหาเริ่มต้น (ตามหลักการ: ใส่ข้อมูลค้นหาก่อน ถึงจะแสดงรายละเอียด)
    search_query = st.text_input("🔍 ค้นหาสินค้า (ชื่อยา, Barcode หรือ รหัสสินค้า)", key="adj_search_box")
    
    if not search_query.strip():
        st.info("ℹ️ กรุณากรอกข้อมูลค้นหา (ชื่อยา, Barcode หรือ รหัสสินค้า) ด้านบน เพื่อแสดงรายการสินค้าและล็อตสำหรับปรับปรุงสต็อก")
    else:
        conn = sqlite3.connect(DB_FILE, timeout=30)
        # ค้นหาจากตาราง products รองรับทั้งชื่อ, บาร์โค้ด และรหัสสินค้า
        query = '''
            SELECT rowid AS product_id, product_code, barcode, name, unit 
            FROM products 
            WHERE name LIKE ? OR barcode LIKE ? OR product_code LIKE ?
        '''
        like_term = f"%{search_query.strip()}%"
        df_matched = pd.read_sql_query(query, conn, params=(like_term, like_term, like_term))
        conn.close()
        
        if df_matched.empty:
            st.warning(f"⚠️ ไม่พบสินค้าที่ตรงกับคำค้นหา: '{search_query}'")
        else:
            st.success(f"✅ พบสินค้าที่ตรงกันทั้งหมด {len(df_matched)} รายการ")
            
            # แปลงรายการสินค้าที่พบเป็นตัวเลือกใน selectbox
            prod_options_adj = [f"[{row['barcode']}] {row['product_code']} - {row['name']} ({row['unit']})" for _, row in df_matched.iterrows()]
            
            selected_prod_adj_str = st.selectbox("เลือกสินค้าที่ต้องการปรับปรุงสต็อก", prod_options_adj, key="adj_product_select")
            
            # ดึง product_id ของตัวที่เลือก
            m_adj_row = df_matched[df_matched.apply(lambda r: f"[{r['barcode']}] {r['product_code']} - {r['name']} ({r['unit']})" == selected_prod_adj_str, axis=1)]
            
            if not m_adj_row.empty:
                target_pid = int(m_adj_row.iloc[0]['product_id'])
                target_pname = m_adj_row.iloc[0]['name']
                target_unit = m_adj_row.iloc[0]['unit']
                
                st.markdown(f"### 📦 รายละเอียดล็อตสินค้า: **{target_pname}**")
                
                # ดึงล็อตทั้งหมดของสินค้านี้ที่มีอยู่ในระบบ
                lot_conn = sqlite3.connect(DB_FILE, timeout=30)
                df_lots = pd.read_sql_query('''
                    SELECT lot_number AS 'เลขล็อต', qty_remaining AS 'จำนวนคงเหลือ', expiry_date AS 'วันหมดอายุ', lot_id 
                    FROM stock_lots 
                    WHERE product_id = ? 
                    ORDER BY expiry_date ASC
                ''', lot_conn, params=(target_pid,))
                lot_conn.close()
                
                if df_lots.empty:
                    st.warning("⚠️ สินค้ารายการนี้ยังไม่มีล็อตสต็อกในระบบ กรุณารับเข้ายา (Stock In)")
                else:
                    # แสดงตารางล็อตปัจจุบัน (ซ่อน lot_id ไม่ให้ผู้ใช้สับสน)
                    st.dataframe(df_lots[['เลขล็อต', 'จำนวนคงเหลือ', 'วันหมดอายุ']], use_container_width=True)
                    
                    # ดึงข้อมูลดิบเพื่อเอา lot_id มาใช้ทำงานต่อ
                    lot_conn2 = sqlite3.connect(DB_FILE, timeout=30)
                    df_lots_raw = pd.read_sql_query('SELECT lot_id, lot_number, qty_remaining, expiry_date FROM stock_lots WHERE product_id = ? ORDER BY expiry_date ASC', lot_conn2, params=(target_pid,))
                    lot_conn2.close()
                    
                    st.markdown("---")
                    st.subheader("📝 ฟอร์มบันทึกการปรับปรุงสต็อก (ตรวจนับ / แก้ไขยอด)")
                    
                    # สร้างตัวเลือกล็อตจากข้อมูลดิบ
                    lot_options = [f"ล็อต: {r['lot_number']} (คงเหลือ: {r['qty_remaining']} {target_unit}, หมดอายุ: {r['expiry_date']})" for _, r in df_lots_raw.iterrows()]
                    
                    selected_lot_str = st.selectbox("เลือกล็อตที่ต้องการปรับปรุง", lot_options, key="adj_lot_select")
                    
                    selected_lot_row = df_lots_raw[df_lots_raw.apply(lambda r: f"ล็อต: {r['lot_number']} (คงเหลือ: {r['qty_remaining']} {target_unit}, หมดอายุ: {r['expiry_date']})" == selected_lot_str, axis=1)]
                    
                    if not selected_lot_row.empty:
                        s_lot_id = int(selected_lot_row.iloc[0]['lot_id'])
                        s_lot_num = selected_lot_row.iloc[0]['lot_number']
                        current_qty = int(selected_lot_row.iloc[0]['qty_remaining'])
                        
                        adj_type = st.radio("ประเภทการปรับปรุง", ["ตั้งค่ายอดคงเหลือใหม่ (Set New Balance)", "ปรับเพิ่ม/ลดจากยอดจริง (Add/Subtract Quantity)"], key="adj_type_radio")
                        
                        if "ตั้งค่า" in adj_type:
                            new_qty = st.number_input("ยอดคงเหลือจริงที่นับได้ (New Balance)", min_value=0, value=current_qty, key="adj_new_qty")
                        else:
                            diff_qty = st.number_input("จำนวนที่ต้องการปรับ (+ เพิ่ม, - ลด เช่น -2 หรือ 5)", value=0, key="adj_diff_qty")
                            new_qty = current_qty + diff_qty
                            if new_qty < 0:
                                st.error("❌ จำนวนคงเหลือหลังปรับปรุงต้องไม่ติดลบ!")
                        
                        adj_note = st.text_input("หมายเหตุการปรับปรุง (เช่น ตรวจนับสต็อกประจำเดือน, สินค้าชำรุดหาย)", value="ปรับปรุงสต็อกสินค้า", key="adj_note_input")
                        
                        if st.button("💾 ยืนยันการปรับปรุงสต็อก", type="primary", key="btn_save_adjustment"):
                            if new_qty < 0:
                                st.error("❌ ไม่สามารถบันทึกได้ เนื่องจากจำนวนคงเหลือติดลบ")
                            else:
                                up_conn = sqlite3.connect(DB_FILE, timeout=30)
                                up_cursor = up_conn.cursor()
                                
                                # 1. อัปเดตตาราง stock_lots
                                up_cursor.execute('UPDATE stock_lots SET qty_remaining = ? WHERE lot_id = ?', (new_qty, s_lot_id))
                                
                                # 2. บันทึกลงตาราง stock_adjustment_logs เพื่อเก็บประวัติเฉพาะของการปรับปรุง
                                today_str = datetime.date.today().strftime('%Y-%m-%d')
                                delta_qty = new_qty - current_qty
                                
                                up_cursor.execute('''
                                    INSERT INTO stock_adjustment_logs (product_id, lot_number, old_qty, new_qty, diff_qty, note, adj_date)
                                    VALUES (?, ?, ?, ?, ?, ?, ?)
                                ''', (target_pid, s_lot_num, current_qty, new_qty, delta_qty, adj_note, today_str))
                                
                                # 3. บันทึกลงตาราง stock_movement เพื่อให้หน้ารายงานรวมอัปเดตด้วย
                                if delta_qty != 0:
                                    movement_type = 'ADJUSTMENT_ADD' if delta_qty > 0 else 'ADJUSTMENT_SUB'
                                    up_cursor.execute('''
                                        INSERT INTO stock_movement (product_id, lot_id, lot_number, type, qty, movement_date, note)
                                        VALUES (?, ?, ?, ?, ?, ?, ?)
                                    ''', (target_pid, s_lot_id, s_lot_num, movement_type, abs(delta_qty), today_str, adj_note))
                                
                                up_conn.commit()
                                up_conn.close()
                                
                                st.success(f"✅ ปรับปรุงสต็อกล็อต {s_lot_num} สำเร็จ! ยอดคงเหลือใหม่คือ {new_qty} {target_unit}")
                                st.rerun()

    st.markdown("---")

    # 6. รายงานประวัติการปรับปรุงสต็อกล่าสุด พร้อมฟังก์ชันพิมพ์รายงาน
    st.subheader("📑 รายงานประวัติการปรับปรุงสต็อกล่าสุด (Stock Adjustment Logs)")
    
    hist_adj_conn = sqlite3.connect(DB_FILE, timeout=30)
    
    col_adj_f1, col_adj_f2 = st.columns([1, 2])
    with col_adj_f1:
        enable_adj_date_filter = st.checkbox("🔍 กรองตามช่วงวันที่ปรับปรุง", key="chk_adj_date_range")
        
    if enable_adj_date_filter:
        col_ad1, col_ad2 = st.columns(2)
        with col_ad1:
            start_adj_date = st.date_input("ตั้งแต่วันที่", datetime.date.today() - datetime.timedelta(days=7), key="adj_start_date")
        with col_ad2:
            end_adj_date = st.date_input("ถึงวันที่", datetime.date.today(), key="adj_end_date")
            
        start_adj_str = start_adj_date.strftime('%Y-%m-%d')
        end_adj_str = end_adj_date.strftime('%Y-%m-%d')
        
        df_adj_history = pd.read_sql_query('''
            SELECT a.adj_date AS 'วันที่ปรับปรุง', p.product_code AS 'รหัสยา', p.barcode AS 'Barcode', 
                p.name AS 'ชื่อยา', a.lot_number AS 'เลขล๊อค', a.old_qty AS 'ยอดเดิม', 
                a.new_qty AS 'ยอดใหม่', a.diff_qty AS 'ผลต่าง (+/-)', p.unit AS 'หน่วย', a.note AS 'หมายเหตุ'
            FROM stock_adjustment_logs a
            JOIN products p ON a.product_id = p.rowid
            WHERE a.adj_date BETWEEN ? AND ? 
            ORDER BY a.adj_id DESC
        ''', hist_adj_conn, params=(start_adj_str, end_adj_str))
    else:
        df_adj_history = pd.read_sql_query('''
            SELECT a.adj_date AS 'วันที่ปรับปรุง', p.product_code AS 'รหัสยา', p.barcode AS 'Barcode', 
                p.name AS 'ชื่อยา', a.lot_number AS 'เลขล๊อค', a.old_qty AS 'ยอดเดิม', 
                a.new_qty AS 'ยอดใหม่', a.diff_qty AS 'ผลต่าง (+/-)', p.unit AS 'หน่วย', a.note AS 'หมายเหตุ'
            FROM stock_adjustment_logs a
            JOIN products p ON a.product_id = p.rowid
            ORDER BY a.adj_id DESC
            LIMIT 15
        ''', hist_adj_conn)
        
    hist_adj_conn.close()
    
    if not df_adj_history.empty:
        render_print_button(df_adj_history, title_text="รายงานประวัติการปรับปรุงสต็อกย้อนหลัง")
    else:
        st.info("ℹ️ ยังไม่มีประวัติการปรับปรุงสต็อกตามช่วงวันที่เลือก")

# ==========================================
# 6. ⚙️ เมนูใหม่: จัดการฐานข้อมูลระบบ (Master Data - Supplier)
# ==========================================
elif menu == "⚙️ จัดการฐานข้อมูลหลัก (Supplier)":
    st.title("⚙️ จัดการฐานข้อมูลหลัก (Supplier)")

    # 1. สร้างตาราง Supplier ในฐานข้อมูล (ถ้ายังไม่มี)
    conn = sqlite3.connect(DB_FILE, timeout=30)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_name TEXT UNIQUE,
            contact_person TEXT,
            phone TEXT,
            address TEXT,
            note TEXT
        )
    """)

    # 📌 ป้องกันเคสโต๊ะเดิมไม่มีคอลัมน์ note ให้มันแอบเติมให้อัตโนมัติทันที
    try:
        cursor.execute("ALTER TABLE suppliers ADD COLUMN note TEXT")
        conn.commit()
    except Exception:
        pass  # ถ้ามีคอลัมน์อยู่แล้ว ให้ข้ามไปเฉยๆ ไม่พัง

    conn.commit()
    conn.close()

    # 2. ฟอร์มเพิ่ม Supplier ใหม่
    with st.form("add_supplier_form"):
        st.subheader("➕ เพิ่มรายชื่อผู้จำหน่าย (Supplier)")
        new_supplier = st.text_input(
            "ชื่อบริษัท / ผู้จำหน่าย (Supplier Name)*",
            placeholder="เช่น บริษัท ฟาร์มา จำกัด",
        )
        sup_phone = st.text_input(
            "เบอร์โทรศัพท์ติดต่อ", placeholder="เช่น 02-123-4567"
        )
        sup_note = st.text_area(
            "หมายเหตุ / ที่อยู่", placeholder="เช่น ซื้อประจำ ได้ส่วนลด 5%"
        )

        submit_sup = st.form_submit_button("💾 บันทึก Supplier ใหม่", use_container_width=True)

        if submit_sup:
            if not new_supplier.strip():
                st.warning("⚠️ กรุณากรอกชื่อ Supplier ก่อนบันทึก")
            else:
                try:
                    conn = sqlite3.connect(DB_FILE, timeout=30)
                    c = conn.cursor()
                    c.execute("""
                        INSERT INTO suppliers (supplier_name, phone, note)
                        VALUES (?, ?, ?)
                    """, (new_supplier.strip(), sup_phone, sup_note))
                    conn.commit()
                    conn.close()
                    st.success(f"🎉 เพิ่ม Supplier '{new_supplier}' สำเร็จเรียบร้อย!")
                    st.rerun()
                except sqlite3.IntegrityError:
                    st.error(
                        f"❌ มีชื่อ Supplier '{new_supplier}' นี้อยู่ในระบบแล้ว"
                        " (ห้ามซ้ำกัน)"
                    )
                except Exception as e:
                    st.error(f"❌ เกิดข้อผิดพลาด: {e}")

    st.markdown("---")

    # 3. แสดงและแก้ไขตารางรายชื่อ Supplier แบบสดๆ (Data Editor)
    st.subheader("📋 จัดการรายชื่อ Supplier ทั้งหมดในระบบ")
    st.info("💡คลิกแก้ข้อความในตารางด้านล่างนี้ได้โดยตรง แก้ไขเสร็จแล้วกดปุ่มบันทึกด้านล่างได้ทันที")

    try:
        conn = sqlite3.connect(DB_FILE, timeout=30)
        df_suppliers = pd.read_sql_query(
            "SELECT id, supplier_name, phone, note FROM suppliers",
            conn,
        )
        conn.close()
    except Exception:
        df_suppliers = pd.DataFrame()

    if not df_suppliers.empty:
        # ใช้ st.data_editor ให้ผู้ใช้แก้ไขข้อมูลในตารางได้โดยตรง
        edited_df = st.data_editor(
            df_suppliers,
            column_config={
                "id": st.column_config.NumberColumn("ID", disabled=True),
                "supplier_name": "ชื่อผู้จำหน่าย (Supplier Name)*",
                "phone": "เบอร์โทรศัพท์",
                "note": "หมายเหตุ / ที่อยู่",
            },
            hide_index=True,
            use_container_width=True,
            key="supplier_data_editor"
        )
        
        # ปุ่มบันทึกการแก้ไขทั้งหมดจากตาราง
        if st.button("💾 บันทึกการแก้ไขข้อมูลทั้งหมด", use_container_width=True, type="primary"):
            try:
                conn = sqlite3.connect(DB_FILE, timeout=30)
                cursor = conn.cursor()
                
                # วนลูปอัปเดตข้อมูลลงฐานข้อมูลทีละแถวตาม ID
                for index, row in edited_df.iterrows():
                    cursor.execute("""
                        UPDATE suppliers 
                        SET supplier_name = ?, phone = ?, note = ? 
                        WHERE id = ?
                    """, (str(row["supplier_name"]).strip(), str(row["phone"]).strip(), str(row["note"]).strip(), int(row["id"])))
                    
                conn.commit()
                conn.close()
                
                # 💡 ใช้ st.toast เด้งแจ้งเตือนมุมขวาบน และเอา st.rerun() ออก เพื่อให้ข้อความโชว์ค้างให้เห็นชัดเจน
                st.toast("✅ บันทึกการแก้ไขข้อมูลทั้งหมดเรียบร้อยแล้ว", icon="🎉")
                st.success("✅ บันทึกการแก้ไขข้อมูลทั้งหมดเรียบร้อยแล้ว")
                
            except Exception as err:
                st.error(f"❌ เกิดข้อผิดพลาดในการบันทึก: {err}")

# ==========================================
# 7. 📊 รายงานและประวัติการทำงาน (Reports)
# ==========================================
elif "📑 รายงาน (Reports)" in menu:
    st.title("📊 รายงานและประวัติการทำงาน (Reports)")
    
    import datetime
    import io
    
    # 🛠️ ตรวจสอบและสร้างตารางทั้งหมดที่จำเป็นล่วงหน้า ป้องกัน Error "no such table"
    init_conn = sqlite3.connect(DB_FILE, timeout=30)
    init_cursor = init_conn.cursor()
    
    init_cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_code TEXT,
            barcode TEXT,
            name TEXT,
            unit TEXT
        )
    ''')
    init_cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_lots (
            lot_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            lot_number TEXT,
            qty_remaining INTEGER,
            expiry_date TEXT
        )
    ''')
    init_cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_in (
            stock_in_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            lot_number TEXT,
            qty_in INTEGER,
            expiry_date TEXT,
            in_date TEXT,
            note TEXT
        )
    ''')
    init_cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_out_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            lot_number TEXT,
            qty_out INTEGER,
            out_date TEXT,
            note TEXT
        )
    ''')
    init_cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_adjustment_logs (
            adj_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            lot_number TEXT,
            old_qty INTEGER,
            new_qty INTEGER,
            diff_qty INTEGER,
            note TEXT,
            adj_date TEXT
        )
    ''')
    init_cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_movement (
            movement_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            lot_id INTEGER,
            lot_number TEXT,
            type TEXT,
            qty INTEGER,
            movement_date TEXT,
            note TEXT
        )
    ''')
    init_conn.commit()
    init_conn.close()

    # ฟังก์ชันแปลง DataFrame เป็นไฟล์ Excel
    def to_excel(df):
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Report')
        return output.getvalue()

    # สร้างแท็บหลัก 5 แท็บ
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📦 สต็อกคงเหลือปัจจุบัน", 
        "📥 ประวัติการรับเข้ายา", 
        "📤 ประวัติการเบิกจ่ายยา", 
        "🔧 ประวัติการปรับปรุงสต็อก", 
        "🔄 ประวัติการเคลื่อนไหวรวม"
    ])

# --- TAB 1: สต็อกคงเหลือปัจจุบัน (เพิ่มระบบกรองและพิมพ์ตามตำแหน่งจัดเก็บ / Shelf) ---
    with tab1:
        st.subheader("📦 รายงานสต็อกยาคงเหลือปัจจุบัน (ตามหลัก FEFO)")
        
        # เชื่อมต่อ Database เพื่อดึงรายชื่อ Shelf ทั้งหมดมาทำตัวเลือก Dropdown
        conn = sqlite3.connect(DB_FILE, timeout=30)
        cursor = conn.cursor()
        
        # ดึงรายชื่อ Shelf ที่มีอยู่ทั้งหมดในระบบมาใส่ตัวเลือก (สมมติว่าตาราง products หรือ stock_lots มีคอลัมน์ shelf)
        # ปรับชื่อตารางและคอลัมน์ให้ตรงกับโครงสร้าง DB จริง
        try:
            cursor.execute("SELECT DISTINCT shelf FROM products WHERE shelf IS NOT NULL AND shelf != '' ORDER BY shelf ASC")
            shelves = [row[0] for row in cursor.fetchall()]
        except Exception:
            shelves = []
            
        with st.expander("🔍 ตัวเลือกการค้นหาและกำหนดวันที่ออกรายงาน", expanded=True):
            col_f1, col_f2, col_f3 = st.columns(3)
            with col_f1:
                search_term = st.text_input("ค้นหาตาม รหัสสินค้า, Barcode หรือ ชื่อยา", placeholder="พิมพ์เพื่อค้นหา...", key="report_stock_search_v4")
            with col_f2:
                # เพิ่มตัวเลือกกรองตาม Shelf
                selected_shelf = st.selectbox("📍 เลือกตำแหน่งจัดเก็บ (Shelf)", ["-- ทุกเชลฟ์ทั้งหมด --"] + shelves, key="report_shelf_select_v4")
            with col_f3:
                report_date = st.date_input("📅 วันที่ออกรายงาน", datetime.date.today(), key="report_issue_date_v4")
        
        # 1. สร้างเงื่อนไข Query พื้นฐาน
        count_query = '''
            SELECT COUNT(*) 
            FROM stock_lots l
            JOIN products p ON l.product_id = p.rowid
            WHERE l.qty_remaining > 0
        '''
        count_params = []
        
        # เงื่อนไขค้นหาตามคำค้น
        if search_term and search_term.strip():
            count_query += " AND (p.name LIKE ? OR p.barcode LIKE ? OR p.product_code LIKE ?)"
            like_val = f"%{search_term.strip()}%"
            count_params.extend([like_val, like_val, like_val])
            
        # เงื่อนไขกรองตาม Shelf ที่เลือก
        if selected_shelf and selected_shelf != "-- ทุกเชลฟ์ทั้งหมด --":
            count_query += " AND p.shelf = ?"
            count_params.append(selected_shelf)
            
        cursor.execute(count_query, count_params)
        total_rows = cursor.fetchone()[0]
        
        if total_rows > 0:
            items_per_page = 50 
            total_pages = max(1, (total_rows + items_per_page - 1) // items_per_page)
            
            # จัดวาง "ช่องเลือกหน้า" กับ "ปุ่ม Excel" ไว้แถวเดียวกันด้านบน
            col_top1, col_top2 = st.columns([2, 1])
            with col_top1:
                current_page = st.number_input("📄 ไปที่หน้าที่", min_value=1, max_value=total_pages, value=1, step=1, key="report_current_page_v4")
            
            offset = (current_page - 1) * items_per_page
            
            # ดึงข้อมูลจริง (เพิ่ม p.shelf เข้าไปในรายงานด้วย เพื่อให้เห็นชัดเจนตอนเดินนับ)
            base_query = '''
                SELECT p.product_code AS 'รหัสยา', p.barcode AS 'Barcode', p.name AS 'ชื่อยา', 
                       p.shelf AS 'เชลฟ์', l.lot_number AS 'เลขล็อต', l.qty_remaining AS 'คงเหลือ', 
                       p.unit AS 'หน่วย', l.expiry_date AS 'วันหมดอายุ'
                FROM stock_lots l
                JOIN products p ON l.product_id = p.rowid
                WHERE l.qty_remaining > 0
            '''
            params = []
            if search_term and search_term.strip():
                base_query += " AND (p.name LIKE ? OR p.barcode LIKE ? OR p.product_code LIKE ?)"
                params.extend([like_val, like_val, like_val])
                
            if selected_shelf and selected_shelf != "-- ทุกเชลฟ์ทั้งหมด --":
                base_query += " AND p.shelf = ?"
                params.append(selected_shelf)
                
            base_query += " ORDER BY p.shelf ASC, p.name ASC, l.expiry_date ASC LIMIT ? OFFSET ?"
            params.extend([items_per_page, offset])
            
            df_current = pd.read_sql_query(base_query, conn, params=params)
            conn.close()
            
            with col_top2:
                st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                excel_data = to_excel(df_current)
                shelf_filename_tag = f"shelf_{selected_shelf}" if selected_shelf != "-- ทุกเชลฟ์ทั้งหมด --" else "all_shelves"
                st.download_button(
                    label="📥 ดาวน์โหลด Excel (หน้านี้)",
                    data=excel_data,
                    file_name=f"stock_{shelf_filename_tag}_page_{current_page}_{report_date.strftime('%Y%m%d')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"dl_stock_current_page_v4_{current_page}",
                    use_container_width=True
                )
            
            shelf_info_text = f" (เฉพาะเชลฟ์: {selected_shelf})" if selected_shelf != "-- ทุกเชลฟ์ทั้งหมด --" else ""
            st.info(f"📋 แสดงผลข้อมูลหน้า {current_page} จาก {total_pages} (ทั้งหมด {total_rows} รายการ{shelf_info_text}, ข้อมูล ณ วันที่: {report_date.strftime('%d/%m/%Y')})")
            
            # 2. แสดงตารางข้อมูลหลัก (มีคอลัมน์เชลฟ์โชว์หรา ชัดเจนตอนเดินนับสต็อก)
            st.dataframe(df_current, use_container_width=True)
            
            # 3. ปุ่มสั่งพิมพ์แบบคลีนๆ (ระบุชื่อเชลฟ์ในหัวหัวข้อรายงานให้เรียบร้อย)
            print_title_text = f"รายงานสต็อกยาคงเหลือ{shelf_info_text} (หน้า {current_page}/{total_pages} ณ วันที่ {report_date.strftime('%d/%m/%Y')})"
            html_table = df_current.to_html(index=False, classes='table', border=0)
            
            print_component_code = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="utf-8">
                <style>
                    body {{ font-family: 'Sarabun', sans-serif; margin: 0; padding: 0; background-color: transparent; }}
                    .print-btn {{
                        display: block; width: 240px; margin: 10px 0; padding: 10px 20px;
                        font-size: 16px; background-color: #27ae60; color: white; border: none;
                        border-radius: 6px; cursor: pointer; font-weight: bold; text-align: center;
                    }}
                    .print-btn:hover {{ background-color: #219653; }}
                    .print-content {{ display: none; }}
                    @media print {{
                        body {{ background-color: white; margin: 20px; color: #333; }}
                        .print-btn {{ display: none; }}
                        .print-content {{ display: block; }}
                        h2 {{ text-align: center; margin-bottom: 20px; }}
                        table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
                        th, td {{ border: 1px solid #b2bec3; padding: 8px 12px; text-align: left; font-size: 14px; }}
                        th {{ background-color: #27ae60; color: white; }}
                        tr:nth-child(even) {{ background-color: #f9f9f9; }}
                    }}
                </style>
            </head>
            <body>
                <button class="print-btn" onclick="window.print()">🖨️ พิมพ์รายงาน ({selected_shelf if selected_shelf != '-- ทุกเชลฟ์ทั้งหมด --' else 'ทั้งหมด'})</button>
                <div class="print-content">
                    <h2>{print_title_text}</h2>
                    {html_table}
                </div>
            </body>
            </html>
            """
            
            import streamlit.components.v1 as components
            components.html(print_component_code, height=60, scrolling=False)
            
        else:
            conn.close()
            st.warning("⚠️ ไม่พบข้อมูลสต็อกคงเหลือตามเงื่อนไขที่ค้นหา กรุณาตรวจสอบคำค้นหาหรือเลือกเชลฟ์ใหม่อีกครั้ง")

    # ---TAB 2 ประวัติการรับยา (หลักการเดียวกับสต็อกคงเหลือ: แบ่งหน้า, ค้นหา, Excel ด้านบน, พิมพ์ด้านล่างแบบไม่ซ้ำซ้อน) ---
    with tab2:
        st.subheader("📥 ประวัติการรับยาเข้าคลัง")
        
        with st.expander("🔍 ตัวเลือกการค้นหาและกำหนดช่วงเวลาประวัติการรับยา", expanded=True):
            col_r1, col_r2, col_r3 = st.columns([2, 1, 1])
            with col_r1:
                search_recv = st.text_input("ค้นหาตาม รหัสสินค้า, Barcode, ชื่อยา, เลขล็อต, Supplier หรือ เลขที่ใบรับเข้า", key="search_recv_input")
            with col_r2:
                start_date_recv = st.date_input("จากวันที่", value=datetime.date.today() - datetime.timedelta(days=30), key="start_date_recv_input")
            with col_r3:
                end_date_recv = st.date_input("ถึงวันที่", value=datetime.date.today(), key="end_date_recv_input")

        try:
            conn = sqlite3.connect(DB_FILE, timeout=30)
            # เปลี่ยนมาดึงจาก stock_lots JOIN กับ products ให้ตรงกับฐานข้อมูลจริง
            query_recv = '''
                SELECT l.receive_date AS 'วันที่รับเข้า', 
                    COALESCE(l.invoice_no, '-') AS 'เลขที่ใบรับเข้า', 
                    COALESCE(l.supplier, '-') AS 'Supplier', 
                    p.product_code AS 'รหัสยา', 
                    COALESCE(p.barcode, '-') AS 'Barcode', 
                    p.name AS 'ชื่อยา', 
                    COALESCE(p.shelf, '-') AS 'เชลฟ์', 
                    l.lot_number AS 'เลขล็อต', 
                    l.qty_initial AS 'จำนวนรับ', 
                    p.unit AS 'หน่วย', 
                    l.expiry_date AS 'วันหมดอายุ'
                FROM stock_lots l 
                JOIN products p ON l.product_id = p.product_code
            '''
            df_recv = pd.read_sql_query(query_recv, conn)
            conn.close()
        except Exception as e:
            st.error(f"❌ เกิดข้อผิดพลาดในการดึงข้อมูล: {e}")
            df_recv = pd.DataFrame()

        if df_recv.empty:
            st.info("ℹ️ ยังไม่มีประวัติการรับยาเข้าคลังในตาราง stock_in โปรดตรวจสอบบันทึกรับเข้า")
        else:
            # ปรับชื่อคอลัมน์ให้เป็นมาตรฐานสำหรับแสดงผล (รองรับทั้งชื่อเก่าและชื่อใหม่)
            rename_map = {}
            for col in df_recv.columns:
                c_low = str(col).lower()
                if c_low in ['date', 'rec_date', 'timestamp', 'created_at', 'receiving_date', 'วันที่รับเข้า']:
                    rename_map[col] = 'วันที่รับเข้า'
                elif c_low in ['invoice_no', 'invoice', 'bill_no', 'เลขที่ใบรับเข้า']:
                    rename_map[col] = 'เลขที่ใบรับเข้า'
                elif c_low in ['supplier', 'supp', 'vendor', 'แหล่งซื้อ', 'ผู้จำหน่าย']:
                    rename_map[col] = 'Supplier'
                elif c_low in ['product_code', 'code', 'item_code', 'รหัสยา']:
                    rename_map[col] = 'รหัสยา'
                elif c_low in ['barcode', 'bc']:
                    rename_map[col] = 'Barcode'
                elif c_low in ['name', 'product_name', 'ชื่อยา']:
                    rename_map[col] = 'ชื่อยา'
                elif c_low in ['shelf', 'location', 'เชลฟ์']:
                    rename_map[col] = 'เชลฟ์'
                elif c_low in ['lot_no', 'lot', 'batch', 'เลขล็อต']:
                    rename_map[col] = 'เลขล็อต'
                elif c_low in ['qty', 'quantity', 'จำนวนรับ']:
                    rename_map[col] = 'จำนวนรับ'
                elif c_low in ['unit', 'หน่วย']:
                    rename_map[col] = 'หน่วย'
                elif c_low in ['exp_date', 'expire_date', 'วันหมดอายุ']:
                    rename_map[col] = 'วันหมดอายุ'
            
            df_recv = df_recv.rename(columns=rename_map)
            
            # ตรวจสอบคอลัมน์จำเป็น ถ้าไม่มีให้สร้างค่าสำรอง
            required_cols = ['วันที่รับเข้า', 'เลขที่ใบรับเข้า', 'Supplier', 'รหัสยา', 'Barcode', 'ชื่อยา', 'เชลฟ์', 'เลขล็อต', 'จำนวนรับ', 'หน่วย', 'วันหมดอายุ']
            for rc in required_cols:
                if rc not in df_recv.columns:
                    df_recv[rc] = '-' if rc not in ['จำนวนรับ'] else 0

            # กรองตามช่วงวันที่
            if not df_recv['วันที่รับเข้า'].astype(str).eq('').all():
                df_recv['วันที่รับเข้า_dt'] = pd.to_datetime(df_recv['วันที่รับเข้า'], errors='coerce').dt.date
                mask_date = (df_recv['วันที่รับเข้า_dt'] >= start_date_recv) & (df_recv['วันที่รับเข้า_dt'] <= end_date_recv)
                filtered_recv = df_recv.loc[mask_date].copy()
            else:
                filtered_recv = df_recv.copy()
            
            # กรองตามคำค้นหา
        if search_recv:
            mask_search = (
                filtered_recv['รหัสยา'].astype(str).str.contains(search_recv, case=False, na=False) |
                filtered_recv['Barcode'].astype(str).str.contains(search_recv, case=False, na=False) |
                filtered_recv['ชื่อยา'].astype(str).str.contains(search_recv, case=False, na=False) |
                filtered_recv['เลขล็อต'].astype(str).str.contains(search_recv, case=False, na=False) |
                filtered_recv['Supplier'].astype(str).str.contains(search_recv, case=False, na=False) |
                filtered_recv['เลขที่ใบรับเข้า'].astype(str).str.contains(search_recv, case=False, na=False)
            )
            filtered_recv = filtered_recv.loc[mask_search]

        # ป้องกัน NameError กรณีฐานข้อมูลว่างเปล่า
        if 'filtered_recv' not in locals():
            filtered_recv = pd.DataFrame()

        if not filtered_recv.empty and 'วันที่รับเข้า_dt' in filtered_recv.columns:
            filtered_recv = filtered_recv.drop(columns=['วันที่รับเข้า_dt'])

        total_recv_rows = len(filtered_recv) if 'filtered_recv' in locals() else 0
        
        if total_recv_rows > 0:
            items_per_page = 50 
            total_pages_recv = max(1, (total_recv_rows + items_per_page - 1) // items_per_page)
            
            # จัดวางโครงสร้างให้เหมือน Tab 3 และ Tab 4 เป๊ะๆ
            col_top1, col_top2 = st.columns([3, 1])
            with col_top1:
                page_number_recv = st.number_input("📄 ไปที่หน้าที่", min_value=1, max_value=total_pages_recv, value=1, step=1, key="page_num_recv")
            
            offset_recv = (page_number_recv - 1) * items_per_page
            paginated_recv_df = filtered_recv.iloc[offset_recv : offset_recv + items_per_page]
            
            with col_top2:
                st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                buffer_recv = io.BytesIO()
                with pd.ExcelWriter(buffer_recv, engine='xlsxwriter') as writer:
                    filtered_recv.to_excel(writer, index=False, sheet_name='Receiving_History')
                
                st.download_button(
                    label="📥 ดาวน์โหลด Excel (รายการที่กรอง)",
                    data=buffer_recv.getvalue(),
                    file_name=f"receiving_history_{start_date_recv}_to_{end_date_recv}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="dl_recv_excel",
                    use_container_width=True
                )
            
            st.caption(f"📊 แสดงผลข้อมูลหน้า {page_number_recv} จาก {total_pages_recv} (ทั้งหมด {total_recv_rows} รายการ, ช่วงวันที่: {start_date_recv} ถึง {end_date_recv})")
            st.dataframe(paginated_recv_df, use_container_width=True)
            
            st.markdown("---")

            table_recv_html = filtered_recv.to_html(classes='print-table', index=False)
            print_recv_component = f"""
            <style>
                .print-btn {{
                    background-color: #28a745; color: white; padding: 10px 20px;
                    border: none; border-radius: 6px; font-weight: bold; cursor: pointer; font-size: 15px;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.15); display: inline-flex; align-items: center; gap: 8px;
                }}
                .print-btn:hover {{ background-color: #218838; }}
                .hidden-print-table {{ display: none; }}
                @media print {{
                    body * {{ visibility: hidden; }}
                    .hidden-print-table, .hidden-print-table * {{ visibility: visible; }}
                    .hidden-print-table {{
                        display: block !important; position: absolute; left: 0; top: 0; width: 100%; background: white;
                    }}
                    .print-table {{
                        width: 100%; border-collapse: collapse; font-family: sans-serif; font-size: 10px;
                    }}
                    .print-table th, .print-table td {{
                        border: 1px solid #ccc; padding: 4px 5px; text-align: left; color: black;
                    }}
                    .print-table th {{
                        background-color: #e9ecef !important; -webkit-print-color-adjust: exact;
                    }}
                }}
            </style>
            
            <button class="print-btn" onclick="window.print()">
                🖨️ พิมพ์รายงานประวัติการรับยาเข้าคลัง ({total_recv_rows} รายการ)
            </button>
            
            <div class="hidden-print-table">
                <h2 style="text-align:center; font-family: sans-serif; margin-bottom: 5px;">รายงานประวัติการรับยาเข้าคลัง</h2>
                <p style="text-align:center; font-family: sans-serif; font-size: 12px; color: #555; margin-bottom: 15px;">ช่วงวันที่ {start_date_recv} ถึง {end_date_recv} (จำนวนทั้งหมด {total_recv_rows} รายการ)</p>
                {table_recv_html}
            </div>
            """
            st.components.v1.html(print_recv_component, height=70)
        else:
            st.warning("⚠️ ไม่พบข้อมูลประวัติการรับยาในช่วงเวลาหรือคำค้นหาที่กำหนด")

    # --- TAB 3 ประวัติการเบิกยาออกจากคลัง (ใช้ตาราง stock_out_logs และคอลัมน์ out_date, qty_out) ---
    with tab3: 
        st.subheader("📤 ประวัติการเบิกยาออกจากคลัง")
        
        with st.expander("🔍 ตัวเลือกการค้นหาและกำหนดช่วงเวลาประวัติการเบิกยา", expanded=True):
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                search_term_out = st.text_input("ค้นหาตาม รหัสสินค้า, Barcode, ชื่อยา หรือ เลขล็อต", placeholder="พิมพ์เพื่อค้นหา...", key="report_out_search_v1")
            with col_f2:
                col_d1, col_d2 = st.columns(2)
                with col_d1:
                    start_date_out = st.date_input("📅 จากวันที่", datetime.date.today() - datetime.timedelta(days=30), key="report_out_start")
                with col_d2:
                    end_date_out = st.date_input("📅 ถึงวันที่", datetime.date.today(), key="report_out_end")
        
        conn = sqlite3.connect(DB_FILE, timeout=30)
        
        # 1. นับจำนวนรายการทั้งหมดตามเงื่อนไขจากตาราง stock_out_logs
        count_query_out = '''
            SELECT COUNT(*) 
            FROM stock_out_logs t
            JOIN products p ON t.product_id = p.rowid
            WHERE DATE(t.out_date) BETWEEN ? AND ?
        '''
        count_params_out = [start_date_out.strftime('%Y-%m-%d'), end_date_out.strftime('%Y-%m-%d')]
        
        if search_term_out and search_term_out.strip():
            count_query_out += " AND (p.name LIKE ? OR p.barcode LIKE ? OR p.product_code LIKE ?)"
            like_val_out = f"%{search_term_out.strip()}%"
            count_params_out.extend([like_val_out, like_val_out, like_val_out])
            
        cursor = conn.cursor()
        cursor.execute(count_query_out, count_params_out)
        total_rows_out = cursor.fetchone()[0]
        
        if total_rows_out > 0:
            items_per_page = 50 
            total_pages_out = max(1, (total_rows_out + items_per_page - 1) // items_per_page)
            
            # จัดวาง "ช่องเลือกหน้า" กับ "ปุ่ม Excel" ไว้แถวเดียวกันด้านบน
            col_top1, col_top2 = st.columns([2, 1])
            with col_top1:
                current_page_out = st.number_input("📄 ไปที่หน้าที่", min_value=1, max_value=total_pages_out, value=1, step=1, key="report_out_page")
            
            offset_out = (current_page_out - 1) * items_per_page
            
            # ดึงข้อมูลเฉพาะหน้าที่เลือกด้วย LIMIT และ OFFSET
            base_query_out = '''
                SELECT t.out_date AS 'วันที่เบิก', p.product_code AS 'รหัสยา', p.barcode AS 'Barcode', 
                       p.name AS 'ชื่อยา', p.shelf AS 'เชลฟ์', 
                       t.qty_out AS 'จำนวนเบิก', p.unit AS 'หน่วย', t.note AS 'หมายเหตุ'
                FROM stock_out_logs t
                JOIN products p ON t.product_id = p.rowid
                WHERE DATE(t.out_date) BETWEEN ? AND ?
            '''
            params_out = [start_date_out.strftime('%Y-%m-%d'), end_date_out.strftime('%Y-%m-%d')]
            
            if search_term_out and search_term_out.strip():
                base_query_out += " AND (p.name LIKE ? OR p.barcode LIKE ? OR p.product_code LIKE ?)"
                params_out.extend([like_val_out, like_val_out, like_val_out])
                
            base_query_out += " ORDER BY t.out_date DESC, p.name ASC LIMIT ? OFFSET ?"
            params_out.extend([items_per_page, offset_out])
            
            df_out = pd.read_sql_query(base_query_out, conn, params=params_out)
            conn.close()
            
            with col_top2:
                st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                excel_data_out = to_excel(df_out)
                st.download_button(
                    label="📥 ดาวน์โหลด Excel (หน้านี้)",
                    data=excel_data_out,
                    file_name=f"dispense_history_page_{current_page_out}_{start_date_out.strftime('%Y%m%d')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"dl_out_page_{current_page_out}",
                    use_container_width=True
                )
            
            st.info(f"📋 แสดงผลข้อมูลหน้า {current_page_out} จาก {total_pages_out} (ทั้งหมด {total_rows_out} รายการ, ช่วงวันที่: {start_date_out.strftime('%d/%m/%Y')} - {end_date_out.strftime('%d/%m/%Y')})")
            
            # 2. แสดงตารางข้อมูลหลักแบบเดี่ยวๆ สะอาดตา ไม่ซ้ำซ้อน
            st.dataframe(df_out, use_container_width=True)
            
            # 3. ปุ่มสั่งพิมพ์แบบคลีนๆ กดปุ่มปุ๊บหน้าต่าง Print ของเบราว์เซอร์เด้งขึ้นมาทันที
            print_title_text_out = f"รายงานประวัติการเบิกยาออกจากคลัง (หน้า {current_page_out}/{total_pages_out} ช่วงวันที่ {start_date_out.strftime('%d/%m/%Y')} - {end_date_out.strftime('%d/%m/%Y')})"
            html_table_out = df_out.to_html(index=False, classes='table', border=0)
            
            print_component_out = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="utf-8">
                <style>
                    body {{ font-family: 'Sarabun', sans-serif; margin: 0; padding: 0; background-color: transparent; }}
                    .print-btn {{
                        display: block; width: 220px; margin: 10px 0; padding: 10px 20px;
                        font-size: 16px; background-color: #27ae60; color: white; border: none;
                        border-radius: 6px; cursor: pointer; font-weight: bold; text-align: center;
                    }}
                    .print-btn:hover {{ background-color: #219653; }}
                    .print-content {{ display: none; }}
                    @media print {{
                        body {{ background-color: white; margin: 20px; color: #333; }}
                        .print-btn {{ display: none; }}
                        .print-content {{ display: block; }}
                        h2 {{ text-align: center; margin-bottom: 20px; }}
                        table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
                        th, td {{ border: 1px solid #b2bec3; padding: 8px 12px; text-align: left; font-size: 14px; }}
                        th {{ background-color: #27ae60; color: white; }}
                        tr:nth-child(even) {{ background-color: #f9f9f9; }}
                    }}
                </style>
            </head>
            <body>
                <button class="print-btn" onclick="window.print()">🖨️ พิมพ์รายงานนี้</button>
                <div class="print-content">
                    <h2>{print_title_text_out}</h2>
                    {html_table_out}
                </div>
            </body>
            </html>
            """
            
            import streamlit.components.v1 as components
            components.html(print_component_out, height=60, scrolling=False)
            
        else:
            conn.close()
            st.warning("⚠️ ไม่พบประวัติการเบิกยาตามช่วงเวลาหรือคำค้นหาที่กำหนด กรุณาตรวจสอบใหม่อีกครั้ง")

    # --- Tab 4: ประวัติการปรับปรุงสต็อก (ใช้ตาราง stock_adjustment_logs และคอลัมน์ adj_date) ---
    with tab4: 
        st.subheader("📝 ประวัติการปรับปรุงสต็อกสินค้า")
        
        with st.expander("🔍 ตัวเลือกการค้นหาและกำหนดช่วงเวลาประวัติการปรับปรุงสต็อก", expanded=True):
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                search_term_adj = st.text_input("ค้นหาตาม รหัสสินค้า, Barcode, ชื่อยา หรือ เลขล็อต", placeholder="พิมพ์เพื่อค้นหา...", key="report_adj_search_v1")
            with col_f2:
                col_d1, col_d2 = st.columns(2)
                with col_d1:
                    start_date_adj = st.date_input("📅 จากวันที่", datetime.date.today() - datetime.timedelta(days=30), key="report_adj_start")
                with col_d2:
                    end_date_adj = st.date_input("📅 ถึงวันที่", datetime.date.today(), key="report_adj_end")
        
        conn = sqlite3.connect(DB_FILE, timeout=30)
        
        # 1. นับจำนวนรายการทั้งหมดตามเงื่อนไขจากตาราง stock_adjustment_logs
        count_query = '''
            SELECT COUNT(*) 
            FROM stock_adjustment_logs t
            JOIN products p ON t.product_id = p.rowid
            WHERE DATE(t.adj_date) BETWEEN ? AND ?
        '''
        count_params = [start_date_adj.strftime('%Y-%m-%d'), end_date_adj.strftime('%Y-%m-%d')]
        
        if search_term_adj and search_term_adj.strip():
            count_query += " AND (p.name LIKE ? OR p.barcode LIKE ? OR p.product_code LIKE ? OR t.lot_number LIKE ?)"
            like_val_adj = f"%{search_term_adj.strip()}%"
            count_params.extend([like_val_adj, like_val_adj, like_val_adj, like_val_adj])
            
        cursor = conn.cursor()
        cursor.execute(count_query, count_params)
        total_rows_adj = cursor.fetchone()[0]
        
        if total_rows_adj > 0:
            items_per_page = 50 
            total_pages_adj = max(1, (total_rows_adj + items_per_page - 1) // items_per_page)
            
            # จัดวาง "ช่องเลือกหน้า" กับ "ปุ่ม Excel" ไว้แถวเดียวกันด้านบน
            col_top1, col_top2 = st.columns([2, 1])
            with col_top1:
                current_page_adj = st.number_input("📄 ไปที่หน้าที่", min_value=1, max_value=total_pages_adj, value=1, step=1, key="report_adj_page")
            
            offset_adj = (current_page_adj - 1) * items_per_page
            
            # ดึงข้อมูลเฉพาะหน้าที่เลือกด้วย LIMIT และ OFFSET
            base_query_adj = '''
                SELECT t.adj_date AS 'วันที่ปรับปรุง', p.product_code AS 'รหัสยา', p.barcode AS 'Barcode', 
                       p.name AS 'ชื่อยา', p.shelf AS 'เชลฟ์', t.lot_number AS 'เลขล็อต', 
                       t.old_qty AS 'จำนวนเดิม', t.new_qty AS 'จำนวนใหม่', t.diff_qty AS 'ผลต่าง', 
                       p.unit AS 'หน่วย', t.note AS 'หมายเหตุ'
                FROM stock_adjustment_logs t
                JOIN products p ON t.product_id = p.rowid
                WHERE DATE(t.adj_date) BETWEEN ? AND ?
            '''
            params_adj = [start_date_adj.strftime('%Y-%m-%d'), end_date_adj.strftime('%Y-%m-%d')]
            
            if search_term_adj and search_term_adj.strip():
                base_query_adj += " AND (p.name LIKE ? OR p.barcode LIKE ? OR p.product_code LIKE ? OR t.lot_number LIKE ?)"
                params_adj.extend([like_val_adj, like_val_adj, like_val_adj, like_val_adj])
                
            base_query_adj += " ORDER BY t.adj_date DESC, p.name ASC LIMIT ? OFFSET ?"
            params_adj.extend([items_per_page, offset_adj])
            
            df_adj = pd.read_sql_query(base_query_adj, conn, params=params_adj)
            conn.close()
            
            with col_top2:
                st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                excel_data_adj = to_excel(df_adj)
                st.download_button(
                    label="📥 ดาวน์โหลด Excel (หน้านี้)",
                    data=excel_data_adj,
                    file_name=f"adjustment_history_page_{current_page_adj}_{start_date_adj.strftime('%Y%m%d')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"dl_adj_page_{current_page_adj}",
                    use_container_width=True
                )
            
            st.info(f"📋 แสดงผลข้อมูลหน้า {current_page_adj} จาก {total_pages_adj} (ทั้งหมด {total_rows_adj} รายการ, ช่วงวันที่: {start_date_adj.strftime('%d/%m/%Y')} - {end_date_adj.strftime('%d/%m/%Y')})")
            
            # 2. แสดงตารางข้อมูลหลักแบบเดี่ยวๆ สะอาดตา ไม่ซ้ำซ้อน
            st.dataframe(df_adj, use_container_width=True)
            
            # 3. ปุ่มสั่งพิมพ์แบบคลีนๆ กดปุ่มปุ๊บหน้าต่าง Print ของเบราว์เซอร์เด้งขึ้นมาทันที
            print_title_text_adj = f"รายงานประวัติการปรับปรุงสต็อก (หน้า {current_page_adj}/{total_pages_adj} ช่วงวันที่ {start_date_adj.strftime('%d/%m/%Y')} - {end_date_adj.strftime('%d/%m/%Y')})"
            html_table_adj = df_adj.to_html(index=False, classes='table', border=0)
            
            print_component_adj = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="utf-8">
                <style>
                    body {{ font-family: 'Sarabun', sans-serif; margin: 0; padding: 0; background-color: transparent; }}
                    .print-btn {{
                        display: block; width: 220px; margin: 10px 0; padding: 10px 20px;
                        font-size: 16px; background-color: #27ae60; color: white; border: none;
                        border-radius: 6px; cursor: pointer; font-weight: bold; text-align: center;
                    }}
                    .print-btn:hover {{ background-color: #219653; }}
                    .print-content {{ display: none; }}
                    @media print {{
                        body {{ background-color: white; margin: 20px; color: #333; }}
                        .print-btn {{ display: none; }}
                        .print-content {{ display: block; }}
                        h2 {{ text-align: center; margin-bottom: 20px; }}
                        table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
                        th, td {{ border: 1px solid #b2bec3; padding: 8px 12px; text-align: left; font-size: 14px; }}
                        th {{ background-color: #27ae60; color: white; }}
                        tr:nth-child(even) {{ background-color: #f9f9f9; }}
                    }}
                </style>
            </head>
            <body>
                <button class="print-btn" onclick="window.print()">🖨️ พิมพ์รายงานนี้</button>
                <div class="print-content">
                    <h2>{print_title_text_adj}</h2>
                    {html_table_adj}
                </div>
            </body>
            </html>
            """
            
            import streamlit.components.v1 as components
            components.html(print_component_adj, height=60, scrolling=False)
            
        else:
            conn.close()
            st.warning("⚠️ ไม่พบประวัติการปรับปรุงสต็อกตามช่วงเวลาหรือคำค้นหาที่กำหนด กรุณาตรวจสอบใหม่อีกครั้ง")

    # --- Tap5 ประวัติการเคลื่อนไหวสต็อก (พร้อมยอดคงเหลือสะสม / Running Balance) ---
    with tab5: 
        st.subheader("📊 รายงานประวัติการเคลื่อนไหวสต็อกสินค้า (พร้อมยอดคงเหลือสะสม)")
        
        with st.expander("🔍 ตัวเลือกการค้นหาและกำหนดช่วงเวลาประวัติการเคลื่อนไหว", expanded=True):
            col_f1, col_f2 = st.columns(2)
            with col_f1:
                search_term_mov = st.text_input("ค้นหาตาม รหัสสินค้า, Barcode, ชื่อยา หรือ เลขล็อต", placeholder="พิมพ์เพื่อค้นหา...", key="report_mov_search_v2")
            with col_f2:
                col_d1, col_d2 = st.columns(2)
                with col_d1:
                    start_date_mov = st.date_input("📅 จากวันที่", datetime.date.today() - datetime.timedelta(days=30), key="report_mov_start_v2")
                with col_d2:
                    end_date_mov = st.date_input("📅 ถึงวันที่", datetime.date.today(), key="report_mov_end_v2")
        
        conn = sqlite3.connect(DB_FILE, timeout=30)
        
        # ดึงข้อมูลทั้งหมดที่ตรงกับเงื่อนไข (เรียงจากเก่าไปใหม่เพื่อคำนวณยอดสะสมถูกต้อง)
        base_query_mov = '''
            SELECT t.movement_date AS 'วันที่เคลื่อนไหว', p.product_code AS 'รหัสยา', p.barcode AS 'Barcode', 
                   p.name AS 'ชื่อยา', p.shelf AS 'เชลฟ์', t.lot_number AS 'เลขล็อต', 
                   t.type AS 'ประเภท', t.qty AS 'จำนวน', p.unit AS 'หน่วย', t.note AS 'หมายเหตุ'
            FROM stock_movement t
            JOIN products p ON t.product_id = p.rowid
            WHERE DATE(t.movement_date) BETWEEN ? AND ?
        '''
        params_mov = [start_date_mov.strftime('%Y-%m-%d'), end_date_mov.strftime('%Y-%m-%d')]
        
        if search_term_mov and search_term_mov.strip():
            like_val_mov = f"%{search_term_mov.strip()}%"
            base_query_mov += " AND (p.name LIKE ? OR p.barcode LIKE ? OR p.product_code LIKE ? OR t.lot_number LIKE ?)"
            params_mov.extend([like_val_mov, like_val_mov, like_val_mov, like_val_mov])
            
        # เรียงจากเก่าไปใหม่เพื่อคำนวณ Running Balance
        base_query_mov += " ORDER BY t.movement_date ASC, t.movement_id ASC"
        
        df_all = pd.read_sql_query(base_query_mov, conn, params=params_mov)
        conn.close()
        
        total_rows_mov = len(df_all)
        
        if total_rows_mov > 0:
            # ฟังก์ชันแปลงจำนวนตามประเภทการเคลื่อนไหวเพื่อคำนวณยอดสะสม (รับเข้าเป็นบวก, เบิกออกเป็นลบ)
            # ฟังก์ชันแปลงจำนวนตามประเภทการเคลื่อนไหวเพื่อคำนวณยอดสะสม (รองรับทั้งภาษาไทยและอังกฤษ)
            def calc_signed_qty(row):
                t_type = str(row['ประเภท']).strip().upper()
                q = float(row['จำนวน'])
                
                # ตรวจสอบกลุ่มที่ทำให้สต็อกลดลง (เบิก, จ่าย, ออก, SUB, OUT)
                if any(k in t_type for k in ['OUT', 'SUB', 'เบิก', 'จ่าย', 'ออก', 'ลด']):
                    return -q
                
                # ตรวจสอบกลุ่มที่ทำให้สต็อกเพิ่มขึ้น (รับ, เข้า, เพิ่ม, IN, ADD, INITIAL)
                elif any(k in t_type for k in ['IN', 'ADD', 'รับ', 'เข้า', 'เพิ่ม', 'INITIAL']):
                    return q
                    
                return q
            
            df_all['signed_qty'] = df_all.apply(calc_signed_qty, axis=1)
            
            # คำนวณยอดคงเหลือสะสม (Running Balance) แยกตาม รหัสยา และ เลขล็อต
            df_all['ยอดคงเหลือ'] = df_all.groupby(['รหัสยา', 'เลขล็อต'])['signed_qty'].cumsum()
            df_all = df_all.drop(columns=['signed_qty'])
            
            # จัดเรียงข้อมูลใหม่ให้แสดงรายการล่าสุดขึ้นก่อนบนสุดสำหรับหน้าจอผู้ใช้งาน
            df_all['temp_date'] = pd.to_datetime(df_all['วันที่เคลื่อนไหว'], errors='coerce')
            df_all = df_all.sort_values(by=['temp_date', 'รหัสยา'], ascending=[False, True]).drop(columns=['temp_date'])
            
            items_per_page = 50 
            total_pages_mov = max(1, (total_rows_mov + items_per_page - 1) // items_per_page)
            
            col_top1, col_top2 = st.columns([2, 1])
            with col_top1:
                current_page_mov = st.number_input("📄 ไปที่หน้าที่", min_value=1, max_value=total_pages_mov, value=1, step=1, key="report_mov_page")
            
            offset_mov = (current_page_mov - 1) * items_per_page
            df_mov_page = df_all.iloc[offset_mov : offset_mov + items_per_page].reset_index(drop=True)
            
            with col_top2:
                st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                excel_data_mov = to_excel(df_mov_page)
                st.download_button(
                    label="📥 ดาวน์โหลด Excel (หน้านี้)",
                    data=excel_data_mov,
                    file_name=f"stock_movement_page_{current_page_mov}_{start_date_mov.strftime('%Y%m%d')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"dl_mov_page_{current_page_mov}",
                    use_container_width=True
                )
            
            st.info(f"📋 แสดงผลข้อมูลหน้า {current_page_mov} จาก {total_pages_mov} (ทั้งหมด {total_rows_mov} รายการ, ช่วงวันที่: {start_date_mov.strftime('%d/%m/%Y')} - {end_date_mov.strftime('%d/%m/%Y')})")
            
            # 2. แสดงตารางข้อมูลหลักพร้อมคอลัมน์ยอดคงเหลือสะสม
            st.dataframe(df_mov_page, use_container_width=True)
            
            # 3. ปุ่มสั่งพิมพ์แบบคลีนๆ เด้งหน้าต่าง Print อัตโนมัติ
            print_title_text_mov = f"รายงานประวัติการเคลื่อนไหวสต็อก (หน้า {current_page_mov}/{total_pages_mov} ช่วงวันที่ {start_date_mov.strftime('%d/%m/%Y')} - {end_date_mov.strftime('%d/%m/%Y')})"
            html_table_mov = df_mov_page.to_html(index=False, classes='table', border=0)
            
            print_component_mov = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="utf-8">
                <style>
                    body {{ font-family: 'Sarabun', sans-serif; margin: 0; padding: 0; background-color: transparent; }}
                    .print-btn {{
                        display: block; width: 220px; margin: 10px 0; padding: 10px 20px;
                        font-size: 16px; background-color: #27ae60; color: white; border: none;
                        border-radius: 6px; cursor: pointer; font-weight: bold; text-align: center;
                    }}
                    .print-btn:hover {{ background-color: #219653; }}
                    .print-content {{ display: none; }}
                    @media print {{
                        body {{ background-color: white; margin: 20px; color: #333; }}
                        .print-btn {{ display: none; }}
                        .print-content {{ display: block; }}
                        h2 {{ text-align: center; margin-bottom: 20px; }}
                        table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
                        th, td {{ border: 1px solid #b2bec3; padding: 8px 12px; text-align: left; font-size: 14px; }}
                        th {{ background-color: #27ae60; color: white; }}
                        tr:nth-child(even) {{ background-color: #f9f9f9; }}
                    }}
                </style>
            </head>
            <body>
                <button class="print-btn" onclick="window.print()">🖨️ พิมพ์รายงานนี้</button>
                <div class="print-content">
                    <h2>{print_title_text_mov}</h2>
                    {html_table_mov}
                </div>
            </body>
            </html>
            """
            
            import streamlit.components.v1 as components
            components.html(print_component_mov, height=60, scrolling=False)
            
        else:
            conn.close()
            st.warning("⚠️ ไม่พบประวัติการเคลื่อนไหวสต็อกตามช่วงเวลาหรือคำค้นหาที่กำหนด กรุณาตรวจสอบใหม่อีกครั้ง")


# ==========================================
# 8. 📄 เมนูใหม่: ระบบใบสั่งซื้อ (Purchase Order - PO)
# ==========================================
elif menu == "📄 จัดการใบสั่งซื้อ (PO)":
    st.title("📄 ระบบใบสั่งซื้อสินค้า (Purchase Order - PO)")

    # ---------------------------------------------------------
    # 0. บล็อกเริ่มต้น: สร้างตารางและเติม Column อัตโนมัติ (ต้องอยู่บนสุด ก่อนรัน Query ใดๆ)
    # ---------------------------------------------------------
    conn = sqlite3.connect(DB_FILE, timeout=30)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS purchase_orders (
            po_id INTEGER PRIMARY KEY AUTOINCREMENT,
            po_number TEXT UNIQUE,
            supplier_name TEXT,
            order_date TEXT,
            total_amount REAL,
            discount REAL,
            vat REAL,
            grand_total REAL,
            status TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS purchase_order_items (
            item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            po_number TEXT,
            product_code TEXT,
            product_name TEXT,
            qty INTEGER,
            price REAL,
            total REAL
        )
    """)
    conn.commit()

    # ตรวจสอบและเพิ่มคอลัมน์ payment_status ถ้ายังไม่มี
    try:
        cursor.execute("SELECT payment_status FROM purchase_orders LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE purchase_orders ADD COLUMN payment_status TEXT DEFAULT 'ค้างจ่าย'")
        conn.commit()

    # ตรวจสอบและเพิ่มคอลัมน์ due_date ถ้ายังไม่มี
    try:
        cursor.execute("SELECT due_date FROM purchase_orders LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE purchase_orders ADD COLUMN due_date TEXT")
        conn.commit()

    conn.close()

    if "po_cart" not in st.session_state:
        st.session_state.po_cart = []

    # ---------------------------------------------------------
    # โหมดแสดงใบสั่งซื้อทางการ (Preview Model)
    # ---------------------------------------------------------
    if "last_saved_po" in st.session_state and st.session_state["last_saved_po"]:
        saved_po = st.session_state["last_saved_po"]

        st.success(f"🎉 กำลังแสดงตัวอย่างใบสั่งซื้อเลขที่ **{saved_po}**")
        
        col_p1, col_p2 = st.columns(2)
        with col_p1:
            if st.button("🔄 สร้างใบสั่งซื้อใหม่ / เคลียร์หน้าจอ", use_container_width=True, key="btn_new_po_preview"):
                del st.session_state.last_saved_po
                st.session_state.po_cart = []
                st.rerun()
        with col_p2:
            if st.button("❌ ปิดหน้าพรีวิวนี้กลับสู่หน้าหลัก", use_container_width=True, key="btn_close_preview"):
                del st.session_state.last_saved_po
                st.rerun()

        st.markdown("---")

        try:
            conn = sqlite3.connect(DB_FILE, timeout=30)
            po_header_df = pd.read_sql_query("SELECT * FROM purchase_orders WHERE po_number = ?", conn, params=(saved_po,))
            po_items_df = pd.read_sql_query("SELECT product_code, product_name, qty, price, total FROM purchase_order_items WHERE po_number = ?", conn, params=(saved_po,))
            conn.close()
            
            if not po_header_df.empty:
                h = po_header_df.iloc[0]
                
                p_number = str(h['po_number'])
                p_date = str(h['order_date'])
                p_supplier = str(h['supplier_name'])
                p_status = str(h['status'])
                
                str_subtotal = f"{h['total_amount']:,.2f}"
                str_discount = f"{h['discount']:,.2f}"
                str_vat = f"{h['vat']:,.2f}"
                str_grand_total = f"{h['grand_total']:,.2f}"
                
                table_rows_html = ""
                if not po_items_df.empty:
                    for _, row in po_items_df.iterrows():
                        r_code = str(row['product_code'])
                        r_name = str(row['product_name'])
                        r_qty = int(row['qty'])
                        r_price = f"{row['price']:,.2f}"
                        r_total = f"{row['total']:,.2f}"
                        
                        table_rows_html += f"""
                        <tr>
                            <td style="border: 1px solid #333; padding: 6px 8px; text-align: center;">{r_code}</td>
                            <td style="border: 1px solid #333; padding: 6px 8px;">{r_name}</td>
                            <td style="border: 1px solid #333; padding: 6px 8px; text-align: center;">{r_qty}</td>
                            <td style="border: 1px solid #333; padding: 6px 8px; text-align: right;">{r_price}</td>
                            <td style="border: 1px solid #333; padding: 6px 8px; text-align: right;">{r_total}</td>
                        </tr>
                        """
                else:
                    table_rows_html = '<tr><td colspan="5" style="text-align: center; padding: 10px;">ไม่พบรายการสินค้า</td></tr>'

                import streamlit.components.v1 as components
                full_po_html = f"""
                <html>
                <head>
                    <meta charset="utf-8">
                    <style>
                        body {{ font-family: sans-serif; background: #f9f9f9; padding: 10px; margin: 0; }}
                        .print-btn {{
                            background-color: #ff4b4b; color: white; padding: 12px 20px; 
                            border: none; border-radius: 6px; cursor: pointer; font-size: 16px; 
                            font-weight: bold; width: 100%; box-shadow: 0 2px 4px rgba(0,0,0,0.1);
                            margin-bottom: 20px;
                        }}
                        .print-btn:hover {{ background-color: #ff2b2b; }}
                        .invoice-box {{
                            border: 1px solid #ccc; padding: 30px; border-radius: 8px; 
                            background-color: #ffffff; max-width: 800px; margin: auto; 
                            font-size: 14px; color: #333; box-shadow: 0 4px 6px rgba(0,0,0,0.05);
                        }}
                        table {{ width: 100%; border-collapse: collapse; margin-top: 15px; margin-bottom: 15px; }}
                        th, td {{ border: 1px solid #333; padding: 8px 10px; }}
                        th {{ background-color: #f2f2f2; text-align: center; }}
                        @media print {{
                            .print-btn {{ display: none !important; }}
                            body {{ background: white !important; padding: 0 !important; }}
                            .invoice-box {{ border: none !important; box-shadow: none !important; max-width: 100% !important; width: 100% !important; padding: 0 !important; margin: 0 !important; }}
                            @page {{ size: auto; margin: 10mm; }}
                        }}
                    </style>
                </head>
                <body>
                    <button class="print-btn" onclick="window.print()">🖨️ พิมพ์ใบสั่งซื้อ / บันทึก PDF</button>
                    <div class="invoice-box">
                        <div style="text-align: center; font-size: 22px; font-weight: bold; margin-bottom: 6px;">ใบสั่งซื้อสินค้า (PURCHASE ORDER)</div>
                        <div style="text-align: center; color: #333; font-size: 15px; font-weight: bold; margin-bottom: 4px;">ร้านรักษ์ยา สาขา 2</div>
                        <div style="text-align: center; color: #666; font-size: 13px; margin-bottom: 15px;">123/45 ถ.สุขุมวิท แขวงคลองเตย เขตคลองเตย กรุงเทพฯ 10110 | โทร. 02-XXX-XXXX</div>
                        <hr style="border: 1px solid #ccc; margin-bottom: 15px;">
                        <p style="margin: 6px 0;"><b>เลขที่ PO:</b> {p_number} &nbsp;&nbsp;&nbsp;&nbsp; <b>วันที่:</b> {p_date}</p>
                        <p style="margin: 6px 0;"><b>ผู้จำหน่าย (Supplier):</b> {p_supplier}</p>
                        <p style="margin: 6px 0;"><b>สถานะ:</b> {p_status}</p>
                        <hr style="border: 1px solid #ccc; margin-top: 15px; margin-bottom: 15px;">
                        <table>
                            <thead>
                                <tr>
                                    <th style="text-align: center;">รหัสสินค้า</th>
                                    <th style="text-align: left;">ชื่อสินค้า</th>
                                    <th style="text-align: center;">จำนวน</th>
                                    <th style="text-align: right;">ราคา/หน่วย</th>
                                    <th style="text-align: right;">ราคารวม</th>
                                </tr>
                            </thead>
                            <tbody>
                                {table_rows_html}
                            </tbody>
                        </table>
                        <div style="text-align: right; margin-top: 15px; line-height: 1.6;">
                            <p style="margin: 4px 0;"><b>ยอดรวม (Subtotal):</b> {str_subtotal} บาท</p>
                            <p style="margin: 4px 0;"><b>ส่วนลด (Discount):</b> {str_discount} บาท</p>
                            <p style="margin: 4px 0;"><b>VAT 7%:</b> {str_vat} บาท</p>
                            <div style="font-size: 18px; font-weight: bold; margin-top: 6px;">ยอดสุทธิทั้งสิ้น (Grand Total): {str_grand_total} บาท</div>
                        </div>
                        <hr style="border: 1px solid #ccc; margin-top: 20px; margin-bottom: 15px;">
                    </div>
                </body>
                </html>
                """
                components.html(full_po_html, height=750, scrolling=True)
                
            else:
                st.warning(f"⚠️ ไม่พบข้อมูลของเลขที่ '{saved_po}' ในระบบ")
                
        except Exception as e:
            st.error(f"ไม่สามารถแสดงพรีวิวใบสั่งซื้อได้: {e}")
            
        st.markdown("---")
        st.stop()

    # ---------------------------------------------------------
    # โหมดสร้างใบสั่งซื้อใหม่ (Creation Mode)
    # ---------------------------------------------------------
    st.subheader("📝 สร้างใบสั่งซื้อสินค้าใหม่หลายรายการ")
    
    col1, col2 = st.columns(2)
    with col1:
        import datetime
        today_str = datetime.date.today().strftime("%Y%m%d")
        
        try:
            conn = sqlite3.connect(DB_FILE, timeout=30)
            cursor = conn.cursor()
            cursor.execute("SELECT po_number FROM purchase_orders WHERE po_number LIKE ?", (f"PO-{today_str}-%",))
            existing_pos = cursor.fetchall()
            conn.close()
            next_seq = len(existing_pos) + 1
            default_po = f"PO-{today_str}-{next_seq:03d}"
        except Exception:
            default_po = f"PO-{today_str}-001"

        po_number = st.text_input("เลขที่ใบสั่งซื้อ (PO Number)", value=default_po, key="po_num_input")
        
        try:
            conn = sqlite3.connect(DB_FILE, timeout=30)
            df_sup = pd.read_sql_query("SELECT supplier_name FROM suppliers", conn)
            conn.close()
            supplier_options = df_sup['supplier_name'].tolist() if not df_sup.empty else []
        except:
            supplier_options = []
            
        selected_supplier = st.selectbox("เลือกผู้จำหน่าย (Supplier)*", options=supplier_options if supplier_options else ["ยังไม่มี Supplier ในระบบ"], key="po_sup_select")

    with col2:
        order_date = st.date_input("วันที่สั่งซื้อ", value=datetime.date.today(), key="po_date_input")
        status = st.selectbox("สถานะใบสั่งซื้อ", options=["รอการส่งมอบ (Pending)", "รับสินค้าครบแล้ว (Completed)"], key="po_status_select")

    st.markdown("---")
    st.subheader("💊 เลือกสินค้าใส่ตะกร้าใบสั่งซื้อ")

    df_final_prod = pd.DataFrame()
    try:
        conn = sqlite3.connect(DB_FILE, timeout=30)
        tables_df = pd.read_sql_query("SELECT name FROM sqlite_master WHERE type='table';", conn)
        target_table = None
        for t in tables_df['name']:
            if t.lower() in ['products', 'inventory', 'stock', 'goods', 'items']:
                target_table = t
                break
        if not target_table:
            for t in tables_df['name']:
                if t.lower() not in ['suppliers', 'purchase_orders', 'purchase_order_items', 'sqlite_sequence']:
                    target_table = t
                    break
        
        if target_table:
            df_products = pd.read_sql_query(f"SELECT * FROM {target_table}", conn)
        else:
            df_products = pd.DataFrame()
        conn.close()
        
        if not df_products.empty:
            cols_lower = [c.lower() for c in df_products.columns]
            original_cols = df_products.columns.tolist()
            
            code_col = next((original_cols[i] for i, c in enumerate(cols_lower) if 'code' in c or 'sku' in c or ('id' in c and c != 'id')), original_cols[0])
            name_col = next((original_cols[i] for i, c in enumerate(cols_lower) if 'name' in c or 'title' in c or 'ชื่อ' in c or 'ยา' in c), original_cols[1] if len(original_cols) > 1 else original_cols[0])
            barcode_col = next((original_cols[i] for i, c in enumerate(cols_lower) if 'bar' in c), None)
            price_col = next((original_cols[i] for i, c in enumerate(cols_lower) if 'price' in c or 'cost' in c or 'ราคา' in c), None)
            
            df_final_prod['product_code'] = df_products[code_col]
            df_final_prod['product_name'] = df_products[name_col]
            df_final_prod['barcode'] = df_products[barcode_col] if barcode_col and barcode_col in df_products.columns else "-"
            df_final_prod['price'] = df_products[price_col] if price_col and price_col in df_products.columns else 0.0
            
            df_final_prod['search_label'] = df_final_prod.apply(
                lambda row: f"[{row['product_code']}] {row['product_name']} (Barcode: {row['barcode']})", axis=1
            )
    except Exception:
        df_final_prod = pd.DataFrame()

    if not df_final_prod.empty:
        col_i1, col_i2, col_i3, col_i4 = st.columns([2, 1, 1, 1])
        
        with col_i1:
            selected_prod_label = st.selectbox(
                "🔍 ค้นหาและเลือกสินค้า", 
                options=df_final_prod['search_label'].tolist(),
                key="po_select_product"
            )
        
        selected_row = df_final_prod[df_final_prod['search_label'] == selected_prod_label].iloc[0]
        suggested_price = float(selected_row['price']) if pd.notna(selected_row['price']) else 0.0

        with col_i2:
            add_qty = st.number_input("จำนวน", min_value=1, value=10, key="po_add_qty")
            
        with col_i3:
            add_price = st.number_input("ราคา/หน่วย (ใส่ 0 ใช้ราคาจากระบบ)", min_value=0.0, value=0.0, key="po_add_price")
            
        with col_i4:
            st.write("") 
            st.write("")
            add_btn = st.button("➕ เพิ่มรายการ", use_container_width=True, key="btn_add_po_item")

        if add_btn:
            add_name = str(selected_row['product_name'])
            add_code = str(selected_row['product_code'])
            final_price = add_price if add_price > 0 else suggested_price
            item_total = add_qty * final_price
            
            st.session_state.po_cart.append({
                "รหัสสินค้า": add_code,
                "ชื่อสินค้า": add_name,
                "จำนวน": add_qty,
                "ราคาต่อหน่วย": final_price,
                "ราคารวม": item_total
            })
            st.success(f"เพิ่ม '{add_name}' ลงในใบสั่งซื้อสำเร็จแล้ว")
            st.rerun()

        subtotal = 0.0
        if st.session_state.po_cart:
            st.markdown("##### 🛒 รายการสินค้าในใบสั่งซื้อนี้:")
            df_cart = pd.DataFrame(st.session_state.po_cart)
            st.dataframe(df_cart, use_container_width=True, hide_index=True)
            subtotal = df_cart["ราคารวม"].sum()
            
            if st.button("🗑️ ล้างรายการทั้งหมดในตะกร้า", key="clear_cart_btn"):
                st.session_state.po_cart = []
                st.rerun()
        else:
            st.warning("⚠️ ยังไม่มีรายการสินค้าในตะกร้า! กรุณากดปุ่ม '➕ เพิ่มรายการ' ด้านบนก่อนบันทึก")
    else:
        st.warning("⚠️ ไม่พบข้อมูลตารางสินค้าในระบบ")

    st.markdown("---")
    st.subheader("💰 สรุปยอดเงินและการคำนวณ")
    
    if "po_cart" in st.session_state and st.session_state["po_cart"]:
        subtotal = sum(item.get("ราคารวม", 0) for item in st.session_state["po_cart"])
    else:
        subtotal = 0.0

    col_c1, col_c2, col_c3 = st.columns(3)
    with col_c1:
        discount = st.number_input("ส่วนลด (บาท)", min_value=0.0, value=0.0, key="po_discount")
    with col_c2:
        after_discount = max(0.0, subtotal - discount)
        vat_amount = after_discount * 0.07
        st.text_input("VAT 7% (คำนวณอัตโนมัติ)", value=f"{vat_amount:.2f} บาท", disabled=True, key="vat_display")
    with col_c3:
        grand_total = after_discount + vat_amount
        st.text_input("ยอดสุทธิทั้งสิ้น (Grand Total)", value=f"{grand_total:.2f} บาท", disabled=True, key="grand_total_display")

    # ปุ่มบันทึก PO
    if st.button("💾 บันทึกและออกใบสั่งซื้อ", use_container_width=True, type="primary", key="save_po_btn"):
        clean_po_number = po_number.strip()
        
        if not supplier_options or selected_supplier == "ยังไม่มี Supplier ในระบบ":
            st.error("❌ กรุณาเพิ่มข้อมูล Supplier ในหน้าจัดการฐานข้อมูลก่อนสร้างใบสั่งซื้อ")
        elif not st.session_state.po_cart:
            st.error("❌ ตะกร้าสินค้ายังว่างอยู่! กรุณากดปุ่ม '➕ เพิ่มรายการ' เพื่อใส่สินค้าก่อนบันทึก")
        else:
            try:
                conn = sqlite3.connect(DB_FILE, timeout=30)
                cursor = conn.cursor()
                
                cursor.execute("""
                    INSERT INTO purchase_orders (po_number, supplier_name, order_date, total_amount, discount, vat, grand_total, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (clean_po_number, selected_supplier, str(order_date), subtotal, discount, vat_amount, grand_total, status))
                
                for item in st.session_state.po_cart:
                    cursor.execute("""
                        INSERT INTO purchase_order_items (po_number, product_code, product_name, qty, price, total)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (clean_po_number, item["รหัสสินค้า"], item["ชื่อสินค้า"], int(item["จำนวน"]), float(item["ราคาต่อหน่วย"]), float(item["ราคารวม"])))
                
                conn.commit()
                conn.close()
                
                st.session_state.last_saved_po = clean_po_number
                st.session_state.po_cart = []
                st.rerun()
                
            except sqlite3.IntegrityError:
                st.error(f"❌ เลขที่ใบสั่งซื้อ '{clean_po_number}' ซ้ำในระบบ กรุณาเปลี่ยนเลขที่ PO")
            except Exception as err:
                st.error(f"❌ เกิดข้อผิดพลาดในการบันทึก: {err}")

    st.markdown("---")
    
    # ---------------------------------------------------------
    # 📋 โหมดประวัติใบสั่งซื้อ พร้อมปุ่ม "แก้ไข" และ "พิมพ์" ท้ายคอลัมน์สถานะ
    # ---------------------------------------------------------
    st.subheader("📋 ประวัติใบสั่งซื้อทั้งหมด (PO History & Search)")
    
    try:
        conn = sqlite3.connect(DB_FILE, timeout=30)
        df_po = pd.read_sql_query("SELECT po_number, supplier_name, order_date, grand_total, status FROM purchase_orders", conn)
        conn.close()
        
        if not df_po.empty:
            search_query = st.text_input("🔍 พิมพ์ค้นหา (เลขที่ PO หรือ ชื่อผู้จำหน่าย)", key="po_search_box")
            
            if search_query:
                mask = (
                    df_po['po_number'].astype(str).str.contains(search_query, case=False, na=False) | 
                    df_po['supplier_name'].astype(str).str.contains(search_query, case=False, na=False)
                )
                df_filtered = df_po[mask]
            else:
                df_filtered = df_po
                
            if not df_filtered.empty:
                # หัวตารางจำลองด้วย columns
                hc1, hc2, hc3, hc4, hc5, hc6, hc7 = st.columns([1.5, 2.2, 1.2, 1.2, 2.2, 1, 1])
                hc1.markdown("**เลขที่ PO**")
                hc2.markdown("**ผู้จำหน่าย**")
                hc3.markdown("**วันที่สั่ง**")
                hc4.markdown("**ยอดสุทธิ**")
                hc5.markdown("**สถานะ**")
                hc6.markdown("**แก้ไข**")
                hc7.markdown("**พิมพ์**")
                st.markdown("---")
                
                for _, row in df_filtered.iterrows():
                    p_num = str(row['po_number'])
                    p_sup = str(row['supplier_name'])
                    p_date = str(row['order_date'])
                    p_total = f"{float(row['grand_total']):,.2f}"
                    p_status = str(row['status'])
                    
                    rc1, rc2, rc3, rc4, rc5, rc6, rc7 = st.columns([1.5, 2.2, 1.2, 1.2, 2.2, 1, 1])
                    rc1.text(p_num)
                    rc2.text(p_sup)
                    rc3.text(p_date)
                    rc4.text(p_total)
                    rc5.text(p_status)
                    
                    with rc6:
                        if p_status == "รอการส่งมอบ (Pending)":
                            if st.button("✏️ แก้ไข", key=f"tbl_edit_{p_num}", use_container_width=True):
                                st.session_state.editing_po = p_num
                                st.rerun()
                        else:
                            st.markdown("-")
                            
                    with rc7:
                        if st.button("🖨️ พิมพ์", key=f"tbl_print_{p_num}", use_container_width=True):
                            st.session_state.last_saved_po = p_num
                            st.rerun()
                
                st.markdown("---")
            else:
                st.warning("⚠️ ไม่พบข้อมูลใบสั่งซื้อที่ตรงกับคำค้นหา")
        else:
            st.info("ℹ️ ยังไม่มีประวัติใบสั่งซื้อในระบบ")
    except Exception as e:
        st.info(f"ℹ️ ยังไม่มีประวัติใบสั่งซื้อหรือเกิดข้อผิดพลาด: {e}")

    # ---------------------------------------------------------
    # 🪟 ป๊อปอัปฟอร์มแก้ไขใบสั่งซื้อ (แสดงเฉพาะเมื่อมีการกดปุ่มแก้ไขในตาราง)
    # ---------------------------------------------------------
    if st.session_state.get('editing_po'):
        target_po_number = st.session_state.editing_po
        
        # โหลดข้อมูลสินค้าและส่วนลดของ PO นี้เข้า session เมื่อเริ่มเปิดป๊อปอัป
        if 'popup_edit_items' not in st.session_state or st.session_state.get('popup_active_po') != target_po_number:
            st.session_state['popup_active_po'] = target_po_number
            try:
                conn = sqlite3.connect(DB_FILE, timeout=30)
                df_items = pd.read_sql_query("SELECT product_code, product_name, qty, price FROM purchase_order_items WHERE po_number = ?", conn, params=(target_po_number,))
                df_po_orig = pd.read_sql_query("SELECT discount FROM purchase_orders WHERE po_number = ?", conn, params=(target_po_number,))
                conn.close()
                
                st.session_state['popup_edit_items'] = []
                for _, row in df_items.iterrows():
                    st.session_state['popup_edit_items'].append({
                        'product_code': row['product_code'],
                        'product_name': row['product_name'],
                        'qty': int(row['qty']),
                        'price': float(row['price'])
                    })
                st.session_state['popup_edit_discount'] = float(df_po_orig.iloc[0]['discount']) if not df_po_orig.empty else 0.0
            except Exception as e:
                st.error(f"ไม่สามารถโหลดข้อมูลมาแก้ไขได้: {e}")
                st.session_state['popup_edit_items'] = []

        with st.container(border=True):
            st.markdown(f"### 🪟 หน้าต่างป๊อปอัป: แก้ไขใบสั่งซื้อเลขที่ `{target_po_number}`")
            st.markdown("---")
            
            items_to_del = []
            for idx, item in enumerate(st.session_state.get('popup_edit_items', [])):
                st.markdown(f"**{idx+1}. {item['product_name']}** (รหัส: `{item['product_code']}`)")
                pc1, pc2, pc3 = st.columns([2, 1, 1])
                with pc1:
                    st.session_state['popup_edit_items'][idx]['qty'] = st.number_input(
                        "จำนวนที่สั่ง", min_value=1, value=item['qty'], key=f"pop_qty_{target_po_number}_{idx}"
                    )
                with pc2:
                    st.session_state['popup_edit_items'][idx]['price'] = st.number_input(
                        "ราคาต่อหน่วย", min_value=0.0, step=0.5, value=item['price'], key=f"pop_price_{target_po_number}_{idx}"
                    )
                with pc3:
                    st.write("")
                    st.write("")
                    if st.button("🗑️ ลบรายการ", key=f"pop_del_{target_po_number}_{idx}", use_container_width=True):
                        items_to_del.append(idx)
                st.markdown("---")
            
            if items_to_del:
                for idx in sorted(items_to_del, reverse=True):
                    st.session_state['popup_edit_items'].pop(idx)
                st.rerun()

            popup_subtotal = sum(i['qty'] * i['price'] for i in st.session_state.get('popup_edit_items', []))
            
            popup_disc = st.number_input(
                "✏️ แก้ไขส่วนลด (บาท)", 
                min_value=0.0, 
                value=float(st.session_state.get('popup_edit_discount', 0.0)), 
                step=1.0, 
                key=f"pop_disc_{target_po_number}"
            )
            st.session_state['popup_edit_discount'] = popup_disc

            popup_after_disc = max(0.0, popup_subtotal - popup_disc)
            popup_vat = popup_after_disc * 0.07
            popup_grand = popup_after_disc + popup_vat

            st.info(f"💰 **ยอดรวมใหม่:** `{popup_subtotal:,.2f}` | **ส่วนลด:** `{popup_disc:,.2f}` | **VAT 7%:** `{popup_vat:,.2f}` | 🌟 **ยอดสุทธิหลังแก้ไข:** `{popup_grand:,.2f}` บาท")

            p_col1, p_col2 = st.columns(2)
            with p_col1:
                if st.button("💾 บันทึกการเปลี่ยนแปลง PO", type="primary", use_container_width=True, key=f"pop_save_{target_po_number}"):
                    if not st.session_state.get('popup_edit_items'):
                        st.warning("⚠️ ไม่สามารถบันทึก PO ที่ไม่มีรายการสินค้าได้")
                    else:
                        try:
                            conn = sqlite3.connect(DB_FILE, timeout=30)
                            cursor = conn.cursor()

                            # ลบรายการเก่าออก แล้วใส่รายการที่แก้ไขใหม่เข้าไปแทน
                            cursor.execute("DELETE FROM purchase_order_items WHERE po_number = ?", (target_po_number,))
                            for item in st.session_state['popup_edit_items']:
                                cursor.execute('''
                                    INSERT INTO purchase_order_items (po_number, product_code, product_name, qty, price, total)
                                    VALUES (?, ?, ?, ?, ?, ?)
                                ''', (target_po_number, item['product_code'], item['product_name'], item['qty'], item['price'], item['qty'] * item['price']))

                            # อัปเดตตารางหัวบิล PO หลัก
                            cursor.execute('''
                                UPDATE purchase_orders 
                                SET total_amount = ?, discount = ?, vat = ?, grand_total = ? 
                                WHERE po_number = ?
                            ''', (popup_subtotal, popup_disc, popup_vat, popup_grand, target_po_number))

                            conn.commit()
                            conn.close()

                            st.success(f"🎉 อัปเดตใบสั่งซื้อ {target_po_number} เรียบร้อยแล้ว!")
                            del st.session_state['editing_po']
                            if 'popup_edit_items' in st.session_state:
                                del st.session_state['popup_edit_items']
                            st.rerun()

                        except Exception as e:
                            st.error(f"❌ เกิดข้อผิดพลาดในการบันทึก: {e}")

            with p_col2:
                if st.button("❌ ปิดหน้าต่างนี้", use_container_width=True, key=f"pop_close_{target_po_number}"):
                    del st.session_state['editing_po']
                    if 'popup_edit_items' in st.session_state:
                        del st.session_state['popup_edit_items']
                    st.rerun()

# ==========================================
# 9. 🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า (Customer Reservation & Order)
# ==========================================
elif menu == "🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า":
    st.title("🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า (Customer Reservation & Order)")
    conn = sqlite3.connect(DB_FILE, timeout=30)

    # สร้างตาราง customers ให้มีรหัสลูกค้า (customer_code)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_code TEXT UNIQUE,
            name TEXT,
            phone TEXT
        )
    """)

    # สร้างตารางเก็บรายการย่อย (กรณีจองหลายรายการใน 1 ใบจอง)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_main_id INTEGER,
        product_code TEXT,
        product_name TEXT,
        qty INTEGER,
        price REAL,
        total REAL
    )
    """)
    
    # สร้างตารางเก็บบันทึกการจองยาของลูกค้า
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS customer_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_code TEXT,
        customer_name TEXT,
        phone TEXT,
        order_date TEXT,
        pickup_date TEXT,
        product_code TEXT,
        product_name TEXT,
        qty INTEGER,
        status TEXT
        )
    """)

    # ป้องกัน Error กรณีตารางเก่าเคยถูกสร้างไปแล้วแต่ยังไม่มีคอลัมน์นี้
    try:
        cursor.execute("ALTER TABLE customer_orders ADD COLUMN customer_code TEXT")
        conn.commit()
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE stock_lots ADD COLUMN product_code TEXT")
        conn.commit()
    except sqlite3.OperationalError:
        pass

    # 2. ป้องกัน Error เผื่อตาราง customer_orders ขาดช่องเก็บเงิน (ส่วนลด, มัดจำ, ยอดรวม)
    try:
        cursor.execute("ALTER TABLE customer_orders ADD COLUMN total_amount REAL")
        cursor.execute("ALTER TABLE customer_orders ADD COLUMN discount REAL")
        cursor.execute("ALTER TABLE customer_orders ADD COLUMN deposit REAL")
        conn.commit()
    except sqlite3.OperationalError:
        pass

    conn.commit()

    st.markdown("---")
    st.subheader("🛒 บันทึกการจองยา / ลูกค้าสั่งซื้อล่วงหน้า")

    # ส่วนเพิ่มรายชื่อลูกค้าใหม่ (มีรหัสลูกค้า)
    with st.expander("➕ เพิ่มรายชื่อลูกค้าใหม่ (มีรหัสลูกค้า)"):
        with st.form("form_add_customer"):
            col_c1, col_c2 = st.columns(2)
            with col_c1:
                new_cust_code = st.text_input("รหัสลูกค้า (เช่น CUST001)")
                new_cust_name = st.text_input("ชื่อ-นามสกุล ลูกค้า")
            with col_c2:
                new_cust_phone = st.text_input("เบอร์โทรศัพท์ติดต่อ")
                st.write("")  # จัดหน้าให้สวยงาม

            submit_new_cust = st.form_submit_button(
                "💾 บันทึกข้อมูลลูกค้าใหม่", use_container_width=True
            )

            if submit_new_cust:
                if new_cust_code and new_cust_name and new_cust_phone:
                    try:
                        cursor.execute(
                            "INSERT INTO customers (customer_code, name, phone) VALUES (?, ?, ?)",
                            (new_cust_code, new_cust_name, new_cust_phone),
                        )
                        conn.commit()
                        st.success(
                            f"🎉 บันทึกรหัสลูกค้า [{new_cust_code}] คุณ {new_cust_name} เรียบร้อยแล้วจ้า!"
                        )
                        st.rerun()
                    except Exception as e:
                        st.error(
                            f"❌ เกิดข้อผิดพลาด (รหัสลูกค้านี้อาจซ้ำในระบบแล้ว): {e}"
                        )
                else:
                    st.warning(
                        "⚠️ กรุณากรอกรหัสลูกค้า ชื่อ และเบอร์โทรให้ครบถ้วนครับ"
                    )

    st.markdown("---")
    st.subheader("🛒 ระบบจองยา / ลูกค้าสั่งซื้อล่วงหน้า (หลายรายการ)")

    # 1. เตรียม Session State สำหรับเก็บตะกร้าสินค้าชั่วคราว
    if "reserve_cart" not in st.session_state:
        st.session_state["reserve_cart"] = []

    # ดึงข้อมูลลูกค้าและสินค้า
    customers_df = pd.read_sql_query(
        "SELECT customer_code, name, phone FROM customers", conn
    )
    products_df = pd.read_sql_query(
        "SELECT product_code, name, unit FROM products", conn
    )

    with st.form("form_add_item_to_cart"):
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            if not customers_df.empty:
                customer_options = customers_df.apply(
                    lambda x: f"{x['customer_code']} - {x['name']}", axis=1
                ).tolist()
                selected_cust_str = st.selectbox(
                    "🔍 เลือกรหัส / ชื่อลูกค้า", customer_options
                )
            else:
                selected_cust_str = None
                st.warning("⚠️ กรุณาเพิ่มข้อมูลลูกค้าก่อน")

            order_date = st.date_input("วันที่สั่งจอง", value=date.today())

        with col_c2:
            pickup_date = st.date_input("วันนัดมารับยา", value=date.today())
            st.write("")

        st.markdown("---")

        # เลือกสินค้าใส่ตะกร้า
        if not products_df.empty:
            product_options = products_df.apply(
                lambda x: f"{x['product_code']} - {x['name']} ({x['unit']})", axis=1
            ).tolist()
            selected_product_str = st.selectbox(
                "💊 เลือกสินค้าที่ต้องการจอง", product_options
            )

            col_q1, col_q2 = st.columns(2)
            with col_q1:
                reserve_qty = st.number_input(
                    "📦 จำนวนที่จอง", min_value=1, value=1, step=1
                )
            with col_q2:
                unit_price = st.number_input(
                    "💰 ราคาต่อหน่วย (บาท)", min_value=0.0, value=0.0, step=1.0
                )
        else:
            selected_product_str = None
            reserve_qty = 1
            unit_price = 0.0

        submit_add_item = st.form_submit_button(
            "➕ เพิ่มรายการนี้ลงในตะกร้า", use_container_width=True
        )

        if submit_add_item:
            if selected_product_str:
                p_code = selected_product_str.split(" - ")[0]
                p_name = selected_product_str.split(" - ")[1].rsplit(" (", 1)[0]
                line_total = reserve_qty * unit_price

                # ยัดลงตะกร้าใน session_state
                st.session_state["reserve_cart"].append({
                    "product_code": p_code,
                    "product_name": p_name,
                    "qty": reserve_qty,
                    "price": unit_price,
                    "total": line_total,
                })
                st.success(f"เพิ่ม {p_name} ลงในตะกร้าแล้วจ้า!")
                st.rerun()
            else:
                st.error("กรุณาเลือกสินค้า")

    # 2. แสดงรายการสินค้าในตะกร้าปัจจุบัน
    if st.session_state["reserve_cart"]:
        st.markdown("### 📋 รายการสินค้าในใบจองนี้")
        cart_df = pd.DataFrame(st.session_state["reserve_cart"])
        st.dataframe(cart_df, use_container_width=True)

        # ปุ่มเคลียร์ตะกร้า
        if st.button("🗑️ ล้างตะกร้าสินค้าทั้งหมด"):
            st.session_state["reserve_cart"] = []
            st.rerun()

        st.markdown("---")

        # 3. ส่วนคำนวณเงิน (รวม, ส่วนลด, มัดจำ, คงเหลือ)
        st.subheader("💵 สรุปยอดเงินและการชำระเงิน")
        subtotal_amount = sum(item["total"] for item in st.session_state["reserve_cart"])

        col_m1, col_m2, col_m3 = st.columns(3)
        with col_m1:
            st.metric(
                label="ราคารวมสินค้า", value=f"{subtotal_amount:,.2f} บาท"
            )
        with col_m2:
            discount_amount = st.number_input(
                "🏷️ ส่วนลด (บาท)", min_value=0.0, value=0.0, step=10.0
            )
        with col_m3:
            deposit_amount = st.number_input(
                "💵 เงินมัดจำ (บาท)", min_value=0.0, value=0.0, step=10.0
            )

        net_amount = subtotal_amount - discount_amount
        balance_due = net_amount - deposit_amount

        st.info(
            f"📌 **ยอดสุทธิหลังหักส่วนลด:** `{net_amount:,.2f} บาท`  |  "
            f"💳 **คงเหลือต้องชำระวันรับของ:** `{balance_due:,.2f} บาท`"
        )
    else:
        discount_amount = 0.0
        deposit_amount = 0.0

    # 4. ปุ่มบันทึกใบจองหลักลงฐานข้อมูล
    if st.button(
        "💾 ยืนยันบันทึกการจองทั้งหมด",
        type="primary",
        use_container_width=True,
    ):
        if selected_cust_str and st.session_state["reserve_cart"]:
            selected_code = selected_cust_str.split(" - ")[0]
            selected_name = selected_cust_str.split(" - ")[1]

            # ดึงเบอร์โทรศัพท์ของลูกค้าจาก DataFrame เพื่อไม่ให้เกิด Error ตัวแปรไม่ถูกประกาศ
            cust_row = customers_df[customers_df["customer_code"] == selected_code]
            cust_phone = (
                cust_row["phone"].values[0]
                if not cust_row.empty and "phone" in cust_row.columns
                else "-"
            )

            # คำนวณยอดเงินทั้งหมดจากตะกร้า
            subtotal_amount = sum(
                item["total"] for item in st.session_state["reserve_cart"]
            )
            net_amount = subtotal_amount - discount_amount

            # บันทึกข้อมูลหัวบิลหลักลง customer_orders
            cursor.execute(
                """
                    INSERT INTO customer_orders (
                        customer_code, customer_name, phone, order_date, pickup_date, 
                        product_code, product_name, qty, status, 
                        total_amount, discount, deposit
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    selected_code,
                    selected_name,
                    cust_phone,
                    str(order_date),
                    str(pickup_date),
                    "MULTI",
                    "จองหลายรายการ",
                    len(st.session_state["reserve_cart"]),
                    "รอรับยา",
                    subtotal_amount,
                    discount_amount,
                    deposit_amount,
                ),
            )

            # ดึง ID ล่าสุดของใบจองหลัก
            main_order_id = cursor.lastrowid

            # วนลูปบันทึกรายการยาทุกตัวในตะกร้าลงตาราง order_items
            for item in st.session_state["reserve_cart"]:
                cursor.execute(
                    """
                        INSERT INTO order_items (order_main_id, product_code, product_name, qty, price, total)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        main_order_id,
                        item["product_code"],
                        item["product_name"],
                        item["qty"],
                        item["price"],
                        item["total"],
                    ),
                )

            conn.commit()
            st.success(
                f"🎉 บันทึกใบจองหลายรายการของ คุณ {selected_name} สำเร็จเรียบร้อยแล้วครับ!"
            )
            # เคลียร์ตะกร้าหลังบันทึกเสร็จ
            st.session_state["reserve_cart"] = []
            st.rerun()
        else:
            st.warning(
                "⚠️ กรุณาเลือกลูกค้าและเพิ่มสินค้าอย่างน้อย 1 รายการก่อนบันทึกครับ"
            )

    st.markdown("---")
    st.subheader("📦 รายการรอดำเนินการ (Active Reservations)")

    orders_df = pd.read_sql_query(
        "SELECT * FROM customer_orders WHERE status = 'รอรับยา' ORDER BY pickup_date ASC",
        conn,
    )

    if not orders_df.empty:
        for index, row in orders_df.iterrows():
            with st.container():
                st.markdown(
                    f"### 🧾 ใบจองเลขที่: #{row['id']} | **ลูกค้า:**"
                    f" [{row['customer_code']}] {row['customer_name']} (TEL:"
                    f" {row['phone']})"
                )
                st.write(
                    f"📅 **วันที่สั่งจอง:** {row['order_date']} | 🗓️ **วันนัดรับ:**"
                    f" {row['pickup_date']}"
                )

                # ดึงรายการยาหลายตัวจากตาราง order_items ของใบจองนี้
                items_df = pd.read_sql_query(
                    f"SELECT product_code AS 'รหัสสินค้า', product_name AS 'ชื่อสินค้า',"
                    f" qty AS 'จำนวน', price AS 'ราคา/หน่วย', total AS"
                    f" 'รวม(บาท)' FROM order_items WHERE order_main_id = {row['id']}",
                    conn,
                )
                st.dataframe(items_df, use_container_width=True)

                # ดึงข้อมูลยอดเงิน (ถ้ามีคอลัมน์รองรับ)
                total_amt = (
                    row.get("total_amount", 0)
                    if "total_amount" in row and row["total_amount"]
                    else sum(items_df["รวม(บาท)"])
                )
                disc = (
                    row.get("discount", 0)
                    if "discount" in row and row["discount"]
                    else 0.0
                )
                dep = (
                    row.get("deposit", 0) if "deposit" in row and row["deposit"] else 0.0
                )
                net = total_amt - disc
                bal = net - dep

                st.info(
                    f"💰 **ราคารวม:** {total_amt:,.2f} บาท | 🏷️ **ส่วนลด:** {disc:,.2f}"
                    f" บาท | 💵 **มัดจำ:** {dep:,.2f} บาท | 💳 **คงเหลือชำระวันรับ:**"
                    f" **{bal:,.2f} บาท**"
                )

                col_btn1, col_btn2, col_btn3 = st.columns([2, 2, 1])

                with col_btn1:
                    if st.button(
                        f"✅ มารับแล้ว & ตัดสต็อก (ใบจอง #{row['id']})",
                        key=f"fulfill_{row['id']}",
                    ):
                        # 1. เช็คสต็อกทุกรายการในตะกร้าก่อนว่าพอไหม
                        can_fulfill = True
                        stock_errors = []
                        for _, item in items_df.iterrows():
                            p_c = item["รหัสสินค้า"]
                            needed_qty = item["จำนวน"]

                            stock_check = pd.read_sql_query(
                                f"SELECT SUM(qty_remaining) as total FROM stock_lots WHERE"
                                f" product_code = '{p_c}' AND qty_remaining > 0",
                                conn,
                            )
                            total_avail = (
                                stock_check["total"].iloc[0]
                                if not stock_check.empty
                                and stock_check["total"].iloc[0] is not None
                                else 0
                            )

                            if total_avail < needed_qty:
                                can_fulfill = False
                                stock_errors.append(
                                    f"- {item['ชื่อสินค้า']}: มีในคลัง {total_avail} หน่วย"
                                    f" (ต้องการ {needed_qty} หน่วย)"
                                )

                        # 2. ถ้าสต็อกพอทุกลายการ ทำการตัดสต็อกแบบ FEFO
                        if can_fulfill:
                            for _, item in items_df.iterrows():
                                p_c = item["รหัสสินค้า"]
                                remaining_to_deduct = item["จำนวน"]

                                lots_to_cut = pd.read_sql_query(
                                    f"SELECT id, qty_remaining FROM stock_lots WHERE"
                                    f" product_code = '{p_c}' AND qty_remaining > 0 ORDER BY"
                                    " expiry_date ASC",
                                    conn,
                                )

                                for _, lot in lots_to_cut.iterrows():
                                    lot_id = lot["id"]
                                    lot_qty = lot["qty_remaining"]

                                    if remaining_to_deduct <= 0:
                                        break

                                    if lot_qty >= remaining_to_deduct:
                                        new_lot_qty = lot_qty - remaining_to_deduct
                                        cursor.execute(
                                            "UPDATE stock_lots SET qty_remaining = ? WHERE id = ?",
                                            (new_lot_qty, lot_id),
                                        )
                                        remaining_to_deduct = 0
                                    else:
                                        remaining_to_deduct -= lot_qty
                                        cursor.execute(
                                            "UPDATE stock_lots SET qty_remaining = 0 WHERE id = ?",
                                            (lot_id,),
                                        )

                            # อัปเดตสถานะใบจองหลักเป็นสำเร็จ
                            cursor.execute(
                                "UPDATE customer_orders SET status = 'สำเร็จ' WHERE id = ?",
                                (row["id"],),
                            )
                            conn.commit()
                            st.success(
                                f"🎉 ตัดสต็อกและอัปเดตสถานะใบจองเลขที่ #{row['id']} ของ"
                                f" {row['customer_name']} เรียบร้อยแล้ว!"
                            )
                            st.rerun()
                        else:
                            st.error(
                                "❌ สต็อกในคลังไม่พอสำหรับบางรายการ:\n" + "\n".join(stock_errors)
                            )

                with col_btn2:
                    if st.button(
                        f"🖨️ พิมพ์ใบสั่งจอง (Slip #{row['id']})",
                        key=f"print_{row['id']}",
                    ):
                        st.session_state[f"show_slip_{row['id']}"] = True

                with col_btn3:
                    # ปุ่มยกเลิกใบจอง
                    if st.button(
                        f"❌ ยกเลิก #{row['id']}",
                        key=f"cancel_{row['id']}",
                        type="secondary",
                    ):
                        cursor.execute(
                            "UPDATE customer_orders SET status = 'ยกเลิก' WHERE id = ?",
                            (row["id"],),
                        )
                        conn.commit()
                        st.warning(f"🚫 ยกเลิกใบจองเลขที่ #{row['id']} เรียบร้อยแล้ว")
                        st.rerun()

                # แสดงหน้าต่างพิมพ์และสั่งเปิด Print Dialog อัตโนมัติ
                if st.session_state.get(f"show_slip_{row['id']}", False):
                    import streamlit.components.v1 as components

                    table_rows = ""
                    for _, itm in items_df.iterrows():
                        table_rows += f"""
                            <tr>
                                <td style="border: 1px solid #ddd; padding: 8px;">{itm['รหัสสินค้า']}</td>
                                <td style="border: 1px solid #ddd; padding: 8px;">{itm['ชื่อสินค้า']}</td>
                                <td style="border: 1px solid #ddd; padding: 8px; text-align: center;">{itm['จำนวน']}</td>
                                <td style="border: 1px solid #ddd; padding: 8px; text-align: right;">{itm['ราคา/หน่วย']:,.2f}</td>
                                <td style="border: 1px solid #ddd; padding: 8px; text-align: right;">{itm['รวม(บาท)']:,.2f}</td>
                            </tr>
                        """

                    print_html = f"""
                        <!DOCTYPE html>
                        <html>
                        <head>
                            <meta charset="utf-8">
                            <title>ใบสั่งจอง #{row['id']}</title>
                            <style>
                                body {{ font-family: 'Tahoma', sans-serif; padding: 20px; color: #000; background: #fff; }}
                                .receipt {{ border: 2px dashed #333; padding: 20px; border-radius: 10px; max-width: 650px; margin: auto; }}
                                h3, p {{ text-align: center; margin: 5px 0; }}
                                .left {{ text-align: left; }}
                                table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
                                th {{ background-color: #f2f2f2; border: 1px solid #ddd; padding: 8px; text-align: left; }}
                            </style>
                        </head>
                        <body>
                            <div class="receipt">
                                <h3>🏥 ใบสั่งจองสินค้า / นัดรับยา</h3>
                                <p>ร้านขายยาของคุณเพื่อน</p>
                                <hr>
                                <p class="left"><b>เลขที่ใบจอง:</b> #{row['id']}</p>
                                <p class="left"><b>วันที่สั่งจอง:</b> {row['order_date']} &nbsp;&nbsp;|&nbsp;&nbsp; <b>วันนัดรับยา:</b> {row['pickup_date']}</p>
                                <p class="left"><b>ลูกค้า:</b> [{row['customer_code']}] {row['customer_name']} &nbsp;&nbsp;|&nbsp;&nbsp; <b>โทร:</b> {row['phone']}</p>
                                <hr>
                                <h4>รายการสินค้า:</h4>
                                <table>
                                    <tr>
                                        <th>รหัสสินค้า</th>
                                        <th>ชื่อสินค้า</th>
                                        <th>จำนวน</th>
                                        <th>ราคา/หน่วย</th>
                                        <th>รวม(บาท)</th>
                                    </tr>
                                    {table_rows}
                                </table>
                                <br>
                                <p class="left"><b>ราคารวม:</b> {total_amt:,.2f} บาท</p>
                                <p class="left"><b>ส่วนลด:</b> {disc:,.2f} บาท</p>
                                <p class="left"><b>เงินมัดจำ:</b> {dep:,.2f} บาท</p>
                                <p class="left" style="font-size: 1.1em; color: red;"><b>ยอดคงเหลือชำระวันรับของ:</b> {bal:,.2f} บาท</p>
                                <hr>
                                <p style="font-size: 0.9em; color: #666;">🙏 ขอบพระคุณที่ใช้บริการครับ กรุณานำใบเสร็จนี้มารับยาตามกำหนด 🙏</p>
                            </div>
                            <script>
                                window.onload = function() {{
                                    window.print();
                                }};
                            </script>
                        </body>
                        </html>
                    """

                    components.html(print_html, height=600, scrolling=True)

                    if st.button(f"✖ ปิดหน้าต่างพิมพ์ #{row['id']}", key=f"close_{row['id']}"):
                        st.session_state[f"show_slip_{row['id']}"] = False
                        st.rerun()

            st.divider()
    else:
        st.info("✨ ไม่มีรายการจองยาที่ค้างอยู่ ณ ตอนนี้ครับ")

# ==========================================
# 10. 📦 ระบบติดตาม PO, การวางบิล และวันครบกำหนดชำระ (PO, Billing & Payment Due)
# ==========================================
elif menu == "📦 ระบบติดตาม PO และการวางบิล":
    st.title("📦 ระบบติดตาม PO, การวางบิล และวันครบกำหนดชำระ")
    conn = sqlite3.connect(DB_FILE, timeout=30)
    cursor = conn.cursor()

    # --- FIX (สำคัญมาก): เอาบรรทัด DROP TABLE IF EXISTS purchase_orders ออก ---
    # เดิมมีคำสั่งนี้อยู่ตรงนี้ ซึ่งจะ "ลบข้อมูล PO ทั้งหมดทิ้ง" ทุกครั้งที่มีคนเปิดเมนูนี้
    # (รวมถึงข้อมูลจากเมนู "จัดการใบสั่งซื้อ (PO)" ที่ใช้ตารางชื่อเดียวกันด้วย)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS purchase_orders (
            po_id INTEGER PRIMARY KEY AUTOINCREMENT,
            po_number TEXT UNIQUE,
            supplier_name TEXT,
            order_date TEXT,
            total_amount REAL,
            discount REAL,
            vat REAL,
            grand_total REAL,
            status TEXT
        )
    """)
    conn.commit()

    # --- FIX: เพิ่มคอลัมน์ที่เมนูนี้ต้องใช้แบบ "defensive" (เช็คก่อนค่อยเพิ่ม) ---
    columns_to_ensure = {
        "po_date": "TEXT",
        "credit_term_days": "INTEGER DEFAULT 30",
        "payment_status": "TEXT DEFAULT 'รอวางบิล'",
        "billing_date": "TEXT",
        "due_date": "TEXT",
    }
    for col_name, col_type in columns_to_ensure.items():
        try:
            cursor.execute(f"SELECT {col_name} FROM purchase_orders LIMIT 1")
        except sqlite3.OperationalError:
            cursor.execute(f"ALTER TABLE purchase_orders ADD COLUMN {col_name} {col_type}")
            conn.commit()

    # แบ่งหน้าทำงานเป็น 3 แท็บหลักเพื่อให้ใช้งานง่าย
    tab1, tab2, tab3 = st.tabs([
        "📝 บันทึก PO ใหม่",
        "📋 จัดการ/อัปเดตวางบิล",
        "🚨 แจ้งเตือนบิลใกล้ครบกำหนด",
    ])

    with tab1:
        st.subheader("📝 บันทึกใบสั่งซื้อ (PO) ใหม่จาก Supplier")

        # --- ดึงรายการ PO ที่เคยสร้างไว้แล้วจากหน้า "📄 จัดการใบสั่งซื้อ (PO)" ---
        # แต่ยังไม่เคยถูกเพิ่มเข้าระบบติดตามวางบิล (เช็คจาก po_date ที่ยังเป็นค่าว่างอยู่)
        try:
            candidates_df = pd.read_sql_query(
                """
                SELECT po_number, supplier_name, order_date, grand_total, total_amount
                FROM purchase_orders
                WHERE po_date IS NULL OR po_date = ''
                ORDER BY po_id DESC
                """,
                conn,
            )
        except Exception:
            candidates_df = pd.DataFrame()

        if candidates_df.empty:
            st.info(
                "✨ ยังไม่มีใบสั่งซื้อ (PO) ที่รอเพิ่มเข้าระบบติดตามวางบิล "
                "กรุณาไปสร้าง PO ที่หน้า '📄 จัดการใบสั่งซื้อ (PO)' ก่อน แล้วค่อยกลับมาที่นี่เพื่อดึงข้อมูล"
            )
        else:
            po_options = candidates_df["po_number"].tolist()
            selected_po_num = st.selectbox(
                "🔍 เลือกเลขที่ใบสั่งซื้อ (PO) ที่ต้องการเริ่มติดตามวางบิล",
                options=po_options,
                key="new_po_select",
            )

            # --- ดึงข้อมูล Supplier + ยอดเงิน ของ PO ที่เลือกมาเติมให้อัตโนมัติ ---
            selected_candidate = candidates_df[candidates_df["po_number"] == selected_po_num].iloc[0]
            auto_supplier = str(selected_candidate["supplier_name"])

            # ใช้ยอดสุทธิ (grand_total) เป็นหลัก ถ้าไม่มีค่อย fallback ไปยอดก่อน VAT (total_amount)
            auto_amount = selected_candidate["grand_total"]
            if pd.isna(auto_amount) or auto_amount == 0:
                auto_amount = selected_candidate["total_amount"]
            auto_amount = float(auto_amount) if pd.notna(auto_amount) else 0.0

            try:
                auto_order_date = datetime.datetime.strptime(
                    str(selected_candidate["order_date"]), "%Y-%m-%d"
                ).date()
            except Exception:
                auto_order_date = date.today()

            col_p1, col_p2 = st.columns(2)
            with col_p1:
                st.text_input(
                    "ชื่อบริษัท Supplier / ตัวแทนจำหน่ายยา (ดึงมาอัตโนมัติจาก PO)",
                    value=auto_supplier,
                    disabled=True,
                )
                po_dt = st.date_input(
                    "วันที่ออก PO", value=auto_order_date, key="new_po_date"
                )
            with col_p2:
                st.text_input(
                    "ยอดเงินรวมของ PO นี้ (บาท) (ดึงมาอัตโนมัติจาก PO)",
                    value=f"{auto_amount:,.2f}",
                    disabled=True,
                )
                credit_term = st.number_input(
                    "เครดิตเทอมเริ่มต้น (วัน เช่น 30, 60)",
                    min_value=0,
                    value=30,
                    step=5,
                    key="new_po_term",
                )

            submitted_po = st.button(
                "💾 เพิ่ม PO นี้เข้าระบบติดตามวางบิล",
                use_container_width=True,
                type="primary",
                key="btn_add_po_billing",
            )

            if submitted_po:
                try:
                    # อัปเดตแถวเดิม (ไม่ใช่ INSERT ใหม่) เพราะ PO นี้มีอยู่ในตารางแล้วจากหน้าจัดการใบสั่งซื้อ
                    cursor.execute(
                        """
                        UPDATE purchase_orders
                        SET po_date = ?, credit_term_days = ?, payment_status = 'รอวางบิล'
                        WHERE po_number = ?
                        """,
                        (str(po_dt), int(credit_term), selected_po_num),
                    )
                    conn.commit()
                    st.success(
                        f"🎉 เพิ่ม PO เลขที่ {selected_po_num} เข้าระบบติดตามวางบิลเรียบร้อยแล้ว!"
                    )
                    st.rerun()
                except Exception as e:
                    st.error(f"❌ เกิดข้อผิดพลาดในการบันทึก: {e}")

    with tab2:
        st.subheader("📋 จัดการและอัปเดตสถานะวางบิล / ชำระเงิน")
        po_df = pd.read_sql_query(
            "SELECT * FROM purchase_orders ORDER BY po_id DESC", conn
        )

        if not po_df.empty:
            st.dataframe(po_df, use_container_width=True)

            st.markdown("---")
            st.write("### ⚙️ อัปเดตข้อมูลเมื่อ Supplier มาวางบิล")

            selected_po = st.selectbox(
                "🔍 เลือกเลขที่ PO ที่ต้องการอัปเดต", po_df["po_number"].tolist()
            )
            current_row = po_df[po_df["po_number"] == selected_po].iloc[0]

            with st.form("form_update_billing"):
                col_u1, col_u2 = st.columns(2)
                with col_u1:
                    # แปลงวันที่วางบิลเดิม (ถ้ามี)
                    # --- FIX: datetime.strptime -> datetime.datetime.strptime ---
                    # ต้นไฟล์ import datetime เป็น "โมดูล" ไม่ใช่คลาส datetime.datetime
                    # โมดูลไม่มีเมธอด .strptime() ตรงๆ ต้องเรียกผ่าน datetime.datetime.strptime
                    raw_billing = current_row["billing_date"]
                    has_billing = bool(raw_billing) and str(raw_billing) not in ("None", "nan", "NaT")
                    default_billing = (
                        datetime.datetime.strptime(
                            str(raw_billing), "%Y-%m-%d"
                        ).date()
                        if has_billing
                        else date.today()
                    )
                    bill_dt = st.date_input(
                        "วันที่ Supplier มาวางบิล", value=default_billing
                    )
                    term = st.number_input(
                        "เครดิตเทอม (วัน)",
                        min_value=0,
                        value=int(current_row["credit_term_days"]) if pd.notna(current_row["credit_term_days"]) else 30,
                        step=1,
                    )
                with col_u2:
                    status_options = ["รอวางบิล", "รอชำระเงิน", "จ่ายเงินแล้ว"]
                    current_status = current_row["payment_status"]
                    current_idx = (
                        status_options.index(current_status)
                        if current_status in status_options
                        else 0
                    )

                    pay_status = st.selectbox(
                        "สถานะการชำระเงิน", status_options, index=current_idx
                    )
                    st.info(
                        "💡 ระบบจะคำนวณ **วันครบกำหนดชำระ (Due Date)** ให้ให้อัตโนมัติจาก วันวางบิล + เครดิตเทอม"
                    )

                update_btn = st.form_submit_button(
                    "🔄 อัปเดตข้อมูลการวางบิล", use_container_width=True
                )

                if update_btn:
                    # คำนวณวันครบกำหนดชำระอัตโนมัติ
                    due_dt = bill_dt + timedelta(days=int(term))
                    cursor.execute(
                        """
                        UPDATE purchase_orders 
                        SET billing_date = ?, credit_term_days = ?, due_date = ?, payment_status = ?
                        WHERE po_number = ?
                    """,
                        (
                            str(bill_dt),
                            int(term),
                            str(due_dt),
                            pay_status,
                            selected_po,
                        ),
                    )
                    conn.commit()
                    st.success(
                        f"🎉 อัปเดต PO {selected_po} สำเร็จ! วันครบกำหนดชำระคือวันที่: **{due_dt}**"
                    )
                    st.rerun()
        else:
            st.info(
                "✨ ยังไม่มีข้อมูลใบสั่งซื้อ (PO) ในระบบ ลองเพิ่มที่แท็บแรกได้เลยครับ"
            )

    with tab3:
        st.subheader(
            "🚨 กล่องแจ้งเตือนด่วน: บิลที่ใกล้ครบกำหนดจ่ายเงิน (ใน 15 วัน / เลยกำหนด)"
        )
        alert_df = pd.read_sql_query(
            "SELECT * FROM purchase_orders WHERE payment_status != 'จ่ายเงินแล้ว' AND due_date IS NOT NULL",
            conn,
        )

        if not alert_df.empty:
            today_d = date.today()
            alert_items = []

            for _, r in alert_df.iterrows():
                # --- FIX: datetime.strptime -> datetime.datetime.strptime (เหตุผลเดียวกับด้านบน) ---
                d_due = datetime.datetime.strptime(r["due_date"], "%Y-%m-%d").date()
                days_left = (d_due - today_d).days

                # แจ้งเตือนกรณีเลยกำหนด หรือเหลือเวลาไม่เกิน 15 วัน
                if days_left <= 15:
                    if days_left < 0:
                        status_time_str = f"❌ เลยกำหนดมาแล้ว {abs(days_left)} วัน!"
                    elif days_left == 0:
                        status_time_str = "⚠️ ครบกำหนดชำระ **วันนี้**!"
                    else:
                        status_time_str = f"⏳ เหลืออีก {days_left} วัน"

                    alert_items.append({
                        "เลขที่ PO": r["po_number"],
                        "Supplier": r["supplier_name"],
                        "ยอดเงิน (บาท)": f"{r['total_amount']:,.2f}",
                        "วันวางบิล": r["billing_date"],
                        "วันครบกำหนด": r["due_date"],
                        "สถานะกำหนดจ่าย": status_time_str,
                        "สถานะบิล": r["payment_status"],
                        "RawDays": days_left,
                    })

            if alert_items:
                alert_df_final = pd.DataFrame(alert_items)
                st.warning(
                    "⚠️ พบรายการบิลที่ต้องเตรียมเงินสด/โอนจ่ายด่วน! ตรวจสอบรายชื่อด้านล่างได้เลยครับ"
                )
                st.dataframe(
                    alert_df_final[[
                        "เลขที่ PO",
                        "Supplier",
                        "ยอดเงิน (บาท)",
                        "วันวางบิล",
                        "วันครบกำหนด",
                        "สถานะกำหนดจ่าย",
                        "สถานะบิล",
                    ]],
                    use_container_width=True,
                )
            else:
                st.success(
                    "🎉 ยอดเยี่ยม! ไม่มีบิลที่ใกล้ครบกำหนดชำระใน 15 วันนี้ สถานะการเงินปกติครับ"
                )
        else:
            st.info(
                "✨ ยังไม่มีรายการที่มีการบันทึก 'วันวางบิล' และ 'วันครบกำหนดชำระ' ในระบบ"
            )

    conn.close()
