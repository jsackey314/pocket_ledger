import streamlit as st
import pandas as pd
import os
import uuid

# -----------------------------
# Config
# -----------------------------
st.set_page_config(page_title="Pocket Ledger", layout="wide")
st.title("Pocket Ledger")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

FILES = {
    "accounts": os.path.join(BASE_DIR, "accounts.csv"),
    "buckets": os.path.join(BASE_DIR, "buckets.csv"),
    "categories": os.path.join(BASE_DIR, "categories.csv"),
    "transactions": os.path.join(BASE_DIR, "transactions.csv"),
}

SCHEMAS = {
    "accounts": ["Account_ID", "Account_Name"],
    "buckets": ["Bucket_ID", "Bucket_Name"],
    "categories": ["Category"],
    "transactions": ["Transaction_ID", "Date", "Type", "Amount", "Account_ID", "Bucket_ID", "Category", "Notes"],
}

# -----------------------------
# Helpers
# -----------------------------
def ensure_csv(file, columns):
    if not os.path.exists(file) or os.path.getsize(file) == 0:
        pd.DataFrame(columns=columns).to_csv(file, index=False)

def load_data():
    return {k: pd.read_csv(v, dtype=str) for k, v in FILES.items()}

def save_data(name, df):
    try:
        df.to_csv(FILES[name], index=False)
    except Exception as e:
        st.error(f"Error saving {name}: {e}")

def generate_id(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:6]}"

# Initialize CSVs
for k in FILES:
    ensure_csv(FILES[k], SCHEMAS[k])

data = load_data()
accounts = data["accounts"]
buckets = data["buckets"]
categories = data["categories"]
transactions = data["transactions"]

# Convert Amount to float and Date to datetime safely
if not transactions.empty:
    transactions["Amount"] = transactions["Amount"].astype(float)
    transactions["Date"] = pd.to_datetime(transactions["Date"], errors="coerce").dt.normalize()

# -----------------------------
# Sidebar - Master Data
# -----------------------------
st.sidebar.header("Master Data")
section = st.sidebar.radio("Manage", ["Accounts", "Buckets", "Categories"])

def manage_master_data(df, key_prefix, column_name):
    st.sidebar.subheader(f"Add {column_name}")
    new_name = st.sidebar.text_input(f"{column_name} Name", key=f"add_{column_name}")

    if st.sidebar.button(f"Add {column_name}"):
        if not new_name.strip():
            st.sidebar.error(f"Enter {column_name.lower()}")
        elif new_name in df[column_name].values:
            st.sidebar.error(f"{column_name} exists")
        else:
            new_row = pd.DataFrame([{
                f"{key_prefix}_ID" if key_prefix else column_name: generate_id(key_prefix) if key_prefix else new_name,
                column_name: new_name
            }])
            df = pd.concat([df, new_row], ignore_index=True)
            save_data(section.lower(), df)
            st.sidebar.success(f"{column_name} added")

    st.sidebar.subheader(f"Remove {column_name}")
    if not df.empty:
        selected = st.sidebar.selectbox(f"Select {column_name}", df[column_name], key=f"remove_{column_name}")
        if st.sidebar.button(f"Delete {column_name}"):
            in_use = False
            if section == "Accounts":
                in_use = selected in transactions["Account_ID"].map(
                    lambda x: accounts.loc[accounts["Account_ID"] == x, "Account_Name"].values[0] if x in accounts["Account_ID"].values else ""
                )
            elif section == "Buckets":
                in_use = selected in transactions["Bucket_ID"].map(
                    lambda x: buckets.loc[buckets["Bucket_ID"] == x, "Bucket_Name"].values[0] if x in buckets["Bucket_ID"].values else ""
                )
            elif section == "Categories":
                in_use = selected in transactions["Category"].values

            if in_use:
                st.sidebar.error(f"{column_name} in use")
            else:
                df = df[df[column_name] != selected]
                save_data(section.lower(), df)
                st.sidebar.success("Deleted")
    return df

if section == "Accounts":
    accounts = manage_master_data(accounts, "ACC", "Account_Name")
elif section == "Buckets":
    buckets = manage_master_data(buckets, "BUC", "Bucket_Name")
elif section == "Categories":
    categories = manage_master_data(categories, "", "Category")

# -----------------------------
# Add Transaction
# -----------------------------
st.header("Add Transaction")

if accounts.empty or buckets.empty or categories.empty:
    st.warning("Create accounts, buckets, and categories first.")
else:
    with st.form("txn_form"):
        col1, col2 = st.columns(2)
        with col1:
            date = st.date_input("Date")
            txn_type = st.selectbox("Type", ["Expense", "Income"])  # purely label
            amount = st.number_input("Amount (use negative for debits)", format="%.2f")
        with col2:
            account_name = st.selectbox("Account", accounts["Account_Name"])
            bucket_name = st.selectbox("Bucket", buckets["Bucket_Name"])
            category = st.selectbox("Category", categories["Category"])
        notes = st.text_input("Notes")

        submitted = st.form_submit_button("Add Transaction")
        if submitted:
            acc_id = accounts.loc[accounts["Account_Name"] == account_name, "Account_ID"].values[0]
            bucket_id = buckets.loc[buckets["Bucket_Name"] == bucket_name, "Bucket_ID"].values[0]
            new_txn = pd.DataFrame([{
                "Transaction_ID": generate_id("TXN"),
                "Date": pd.Timestamp(date),
                "Type": txn_type,
                "Amount": float(amount),  # negative allowed
                "Account_ID": acc_id,
                "Bucket_ID": bucket_id,
                "Category": category,
                "Notes": notes
            }])
            transactions = pd.concat([transactions, new_txn], ignore_index=True)
            save_data("transactions", transactions)
            st.success("Transaction added")

# -----------------------------
# Dashboard
# -----------------------------
st.header("Dashboard")

if not transactions.empty:
    min_date = transactions["Date"].min().date()
    max_date = transactions["Date"].max().date()

    col1, col2 = st.columns(2)
    with col1:
        start_date = st.date_input("Start Date", value=min_date)
    with col2:
        end_date = st.date_input("End Date", value=max_date)

    filtered_tx = transactions[
        (transactions["Date"].dt.date >= start_date) &
        (transactions["Date"].dt.date <= end_date)
    ]

    # Accounts summary
    st.subheader("Accounts")
    acc_sum = filtered_tx.groupby("Account_ID")["Amount"].sum().reset_index()
    acc_view = accounts.merge(acc_sum, on="Account_ID", how="left").fillna(0)
    acc_view["Balance"] = acc_view["Amount"].apply(lambda x: f"GHS {x:,.2f}")
    st.table(acc_view[["Account_Name", "Balance"]].rename(columns={"Account_Name": "Account"}))

    # Buckets summary
    st.subheader("Buckets")
    buck_sum = filtered_tx.groupby("Bucket_ID")["Amount"].sum().reset_index()
    buck_view = buckets.merge(buck_sum, on="Bucket_ID", how="left").fillna(0)
    buck_view["Balance"] = buck_view["Amount"].apply(lambda x: f"GHS {x:,.2f}")
    st.table(buck_view[["Bucket_Name", "Balance"]].rename(columns={"Bucket_Name": "Bucket"}))

    # Category chart
    st.subheader("Spending by Category")
    cat_sum = filtered_tx.groupby("Category")["Amount"].sum()
    st.bar_chart(cat_sum)

# -----------------------------
# Transactions Table
# -----------------------------
st.header("Transactions")

if filtered_tx.empty:
    st.info("No transactions yet for selected dates.")
else:
    tx = filtered_tx.merge(accounts, on="Account_ID", how="left").merge(buckets, on="Bucket_ID", how="left")
    tx_display = tx[["Transaction_ID", "Date", "Account_Name", "Bucket_Name", "Category", "Amount", "Notes"]]
    tx_display.columns = ["ID", "Date", "Account", "Bucket", "Category", "GHS", "Notes"]

    for idx, row in tx_display.iterrows():
        col1, col2 = st.columns([8, 1])
        with col1:
            date_str = pd.to_datetime(row["Date"]).strftime("%Y-%m-%d")
            amount_str = f"GHS {float(row['GHS']):,.2f}"
            if float(row["GHS"]) < 0:
                st.markdown(
                    f"{date_str} | {row['Account']} | {row['Bucket']} | {row['Category']} | "
                    f"<span style='color:red'>{amount_str}</span> | {row['Notes']}", unsafe_allow_html=True
                )
            else:
                st.markdown(
                    f"{date_str} | {row['Account']} | {row['Bucket']} | {row['Category']} | "
                    f"<span style='color:green'>{amount_str}</span> | {row['Notes']}", unsafe_allow_html=True
                )
        with col2:
            if st.button("🗑️", key=f"del_{row['ID']}"):
                transactions = transactions[transactions["Transaction_ID"] != row["ID"]]
                save_data("transactions", transactions)
                st.experimental_rerun()