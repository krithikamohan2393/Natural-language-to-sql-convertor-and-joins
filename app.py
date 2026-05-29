"""
🎓 Secure Natural Language to SQL Converter
Developer : Krithika ❤️
"""

import time
import sqlite3
import re
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from auth_utils import valid_password
from db_utils import (
    create_tables,
    username_exists,
    register_user,
    login_user,
    get_user_role,
    check_rate_limit,
    record_failed_attempt,
    reset_failed_attempts,
    change_password,
    log_activity,
    get_activity_log,
    get_all_activity_log,
    get_all_users,
    save_query,
    get_saved_queries,
    delete_saved_query,
    get_conn,
)
from sql_utils import ask_claude_sql, regex_to_sql
from file_utils import read_uploaded_file

# ──────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────
st.set_page_config(
    page_title="Secure NL to SQL",
    layout="wide",
    page_icon="🎓",
)

MAX_LOGIN_ATTEMPTS      = 5

# Bootstrap DB
create_tables()

# ──────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────

def time_ago(ts_str: str) -> str:
    try:
        diff = datetime.now() - datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
        m = int(diff.total_seconds() // 60)
        if m < 1:    return "just now"
        if m < 60:   return f"{m}m ago"
        if m < 1440: return f"{m // 60}h ago"
        return f"{m // 1440}d ago"
    except Exception:
        return ts_str

# ──────────────────────────────────────────────
# SESSION STATE DEFAULTS
# ──────────────────────────────────────────────
DEFAULTS = {
    "logged_in":          False,
    "page":               "Dashboard",
    "query_history":      [],
    "username":           "",
    "role":               "user",
    "file_query_prefill": "",
    "uploaded_df":        None,
    "uploaded_filename":  "",
    "uploaded_df2":       None,
    "uploaded_filename2": "",
}
for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v



# ══════════════════════════════════════════════
# LOGIN / REGISTER PAGE
# ══════════════════════════════════════════════
if not st.session_state.logged_in:
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        st.title("🔐 Secure Authentication")
        st.caption("Default admin  →  username: `admin`  |  password: `Admin@123`")

        menu     = st.radio("", ["Login", "Register"], horizontal=True)
        username = st.text_input("Username")

        if menu == "Register":
            pw  = st.text_input("Password",         type="password")
            pw2 = st.text_input("Confirm Password", type="password")
            if st.button("Register", use_container_width=True):
                if pw != pw2:
                    st.error("Passwords do not match.")
                else:
                    ok, msg = valid_password(pw)
                    if not ok:
                        st.error(msg)
                    elif username_exists(username):
                        st.warning(f"⚠️ Username **{username}** already exists. Please log in.")
                    elif register_user(username, pw):
                        st.success(f"✅ Registered! Switch to Login and sign in as **{username}**.")
                    else:
                        st.error("Registration failed. Please try again.")

        else:  # Login
            pw = st.text_input("Password", type="password")
            if st.button("Login", use_container_width=True):
                allowed, wait = check_rate_limit(username)
                if not allowed:
                    st.error(f"🔒 Account locked. Try again in {wait}s.")
                elif login_user(username, pw):
                    reset_failed_attempts(username)
                    st.session_state.update({
                        "logged_in":     True,
                        "username":      username,
                        "role":          get_user_role(username),
                    })
                    st.rerun()
                else:
                    record_failed_attempt(username)
                    conn = get_conn()
                    row  = conn.execute(
                        "SELECT failed_attempts FROM users WHERE username=?", (username,)
                    ).fetchone()
                    conn.close()
                    left = MAX_LOGIN_ATTEMPTS - (row[0] if row else 1)
                    if left <= 0:
                        st.error("🔒 Too many attempts. Account locked for 5 minutes.")
                    else:
                        st.error(f"❌ Invalid credentials. {left} attempt(s) remaining.")

# ══════════════════════════════════════════════
# MAIN APPLICATION
# ══════════════════════════════════════════════
else:
    role = st.session_state.role

    # ── Sidebar ────────────────────────────────
    st.sidebar.success(f"👤 {st.session_state.username}  ({role})")

    if st.sidebar.button("🚪 Logout"):
        for k, v in DEFAULTS.items():
            st.session_state[k] = v
        st.rerun()

    st.sidebar.markdown("---")

    st.sidebar.title("📘 Project Info")
    st.sidebar.markdown("""
**🎓 Secure NL → SQL**
👩‍💻 Developer: Krithika ❤️
🤖 NL→SQL
🔐 SHA-256 + Rate Limit
📊 Multi-chart + Heatmap
🔖 Saved Queries
🔑 Change Password
📂 Multi-file JOIN
""")

    nav_items = ["Dashboard", "Saved Queries", "Profile", "Query History"]
    if role == "admin":
        nav_items.append("Admin Panel")
    st.session_state.page = st.sidebar.radio("Navigation", nav_items)

    # ══════════════════════════════════════════
    # PROFILE PAGE
    # ══════════════════════════════════════════
    if st.session_state.page == "Profile":
        st.title("👤 User Profile")
        c1, c2 = st.columns(2)
        c1.info(f"**Username:** {st.session_state.username}")
        c2.info(f"**Role:** {role}")

        st.subheader("🔑 Change Password")
        with st.form("change_pw_form"):
            old = st.text_input("Current Password", type="password")
            n1  = st.text_input("New Password",     type="password")
            n2  = st.text_input("Confirm New",      type="password")
            if st.form_submit_button("Update Password"):
                if n1 != n2:
                    st.error("New passwords don't match.")
                else:
                    ok, msg = change_password(st.session_state.username, old, n1)
                    st.success(msg) if ok else st.error(msg)

        st.subheader("🕓 My Query History (All Sessions)")
        df_log = get_activity_log(st.session_state.username)
        if df_log.empty:
            st.info("No queries yet.")
        else:
            st.dataframe(df_log, use_container_width=True)

    # ══════════════════════════════════════════
    # SAVED QUERIES PAGE
    # ══════════════════════════════════════════
    elif st.session_state.page == "Saved Queries":
        st.title("🔖 Saved Queries")
        df_sq = get_saved_queries(st.session_state.username)
        if df_sq.empty:
            st.info("No saved queries yet. Run a query on Dashboard and click ⭐ Save.")
        else:
            for _, row in df_sq.iterrows():
                with st.expander(f"⭐ {row['label']}  —  {time_ago(row['created'])}"):
                    st.write(f"**Query:** {row['nl_query']}")
                    st.code(row["sql_query"], language="sql")
                    col_a, col_b = st.columns(2)
                    if col_a.button("🗑 Delete", key=f"del_{row['id']}"):
                        delete_saved_query(row["id"])
                        st.rerun()
                    if col_b.button("▶ Run Again", key=f"run_{row['id']}"):
                        st.session_state["file_query_prefill"] = row["nl_query"]
                        st.session_state.page = "Dashboard"
                        st.rerun()

    # ══════════════════════════════════════════
    # QUERY HISTORY PAGE
    # ══════════════════════════════════════════
    elif st.session_state.page == "Query History":
        st.title("🕓 Query History — This Session")
        if not st.session_state.query_history:
            st.info("No queries yet this session.")
        else:
            for i, entry in enumerate(reversed(st.session_state.query_history)):
                idx = len(st.session_state.query_history) - i
                with st.expander(f"#{idx}  {entry['nl']}  🕒 {entry['time']}"):
                    st.code(entry["sql"], language="sql")

    # ══════════════════════════════════════════
    # ADMIN PANEL
    # ══════════════════════════════════════════
    elif st.session_state.page == "Admin Panel":
        st.title("🛠 Admin Panel")
        tab1, tab2 = st.tabs(["👥 Users", "📋 Activity Log"])

        with tab1:
            st.dataframe(get_all_users(), use_container_width=True)

        with tab2:
            df_all = get_all_activity_log()
            if df_all.empty:
                st.info("No activity yet.")
            else:
                st.dataframe(df_all, use_container_width=True)
                st.download_button(
                    "⬇ Download Log CSV",
                    df_all.to_csv(index=False).encode(),
                    "activity_log.csv",
                    "text/csv",
                )

    # ══════════════════════════════════════════
    # DASHBOARD (main)
    # ══════════════════════════════════════════
    else:
        st.title("🎓 Secure Natural Language → SQL Converter")

        # ── File Upload ────────────────────────
        st.subheader("📂 Upload Your Data File(s)")
        uc1, uc2 = st.columns(2)
        with uc1:
            st.markdown("**File 1 — Primary**")
            uf1 = st.file_uploader(
                "Upload CSV / XLSX / DOCX", type=["csv", "xlsx", "xls", "docx"], key="up1"
            )
        with uc2:
            st.markdown("**File 2 — Optional (for JOIN)**")
            uf2 = st.file_uploader(
                "Upload second file",       type=["csv", "xlsx", "xls", "docx"], key="up2"
            )

        if uf1:
            try:
                st.session_state.uploaded_df       = read_uploaded_file(uf1)
                st.session_state.uploaded_filename  = uf1.name
            except Exception as e:
                st.error(f"Could not read File 1: {e}")

        if uf2:
            try:
                st.session_state.uploaded_df2      = read_uploaded_file(uf2)
                st.session_state.uploaded_filename2 = uf2.name
            except Exception as e:
                st.error(f"Could not read File 2: {e}")

        df1 = st.session_state.uploaded_df
        df2 = st.session_state.uploaded_df2

        # ── KPI Cards ─────────────────────────
        if df1 is not None:
            fname        = st.session_state.uploaded_filename
            numeric_cols = df1.select_dtypes(include=["int64", "float64"]).columns.tolist()
            st.subheader(f"📊 Dataset Overview: `{fname}`")
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("📄 Rows",    len(df1))
            k2.metric("🗂 Columns", len(df1.columns))
            if numeric_cols:
                k3.metric(f"📈 Avg {numeric_cols[0]}", round(float(df1[numeric_cols[0]].mean()), 2))
                k4.metric(f"🔺 Max {numeric_cols[0]}", df1[numeric_cols[0]].max())
            else:
                k3.metric("⚠️ Null Cells", int(df1.isnull().sum().sum()))
                k4.metric("📋 Format",     fname.rsplit(".", 1)[-1].upper())
        else:
            st.info("👆 Upload a file above to get started.")

        st.markdown("---")

        if df1 is not None:
            columns      = df1.columns.tolist()
            numeric_cols = df1.select_dtypes(include=["int64", "float64"]).columns.tolist()
            cat_cols     = df1.select_dtypes(include="object").columns.tolist()

            # Push to in-memory SQLite
            conn = get_conn()
            df1.to_sql("uploaded_data", conn, if_exists="replace", index=False)
            if df2 is not None:
                df2.to_sql("uploaded_data2", conn, if_exists="replace", index=False)
            conn.close()

            # ── Data Cleaning Report ───────────
            with st.expander("🔍 Data Cleaning Report"):
                r1, r2 = st.columns(2)
                with r1:
                    st.markdown("**Null counts per column:**")
                    st.dataframe(df1.isnull().sum().rename("Null Count"), use_container_width=True)
                with r2:
                    st.markdown("**Data types:**")
                    st.dataframe(df1.dtypes.astype(str).rename("Type"), use_container_width=True)

                dup = df1.duplicated().sum()
                if dup > 0:
                    st.warning(f"⚠️ {dup} duplicate row(s) found.")
                    if st.button("🧹 Remove Duplicates"):
                        st.session_state.uploaded_df = df1.drop_duplicates()
                        st.rerun()
                else:
                    st.success("✅ No duplicate rows found.")

            st.dataframe(df1, use_container_width=True)
            st.info(f"📌 Available columns: **{', '.join(columns)}**")
            st.markdown("---")

            # ── Charts Dashboard ───────────────
            with st.expander("📊 Multi-Chart Dashboard + Correlation Heatmap"):
                if numeric_cols and cat_cols:
                    dc1, dc2 = st.columns(2)
                    xd = dc1.selectbox("X-axis (category)", cat_cols,    key="dx")
                    yd = dc2.selectbox("Y-axis (numeric)",  numeric_cols, key="dy")
                    if st.button("🔄 Generate All Charts"):
                        ch1, ch2, ch3 = st.columns(3)
                        with ch1:
                            st.plotly_chart(
                                px.bar(df1, x=xd, y=yd, title="Bar Chart",
                                       color=yd, color_continuous_scale="Blues"),
                                use_container_width=True,
                            )
                        with ch2:
                            st.plotly_chart(
                                px.pie(df1, names=xd, values=yd, title="Pie Chart"),
                                use_container_width=True,
                            )
                        with ch3:
                            st.plotly_chart(
                                px.line(df1.sort_values(xd), x=xd, y=yd,
                                        title="Line Chart", markers=True),
                                use_container_width=True,
                            )
                else:
                    st.info("Upload a file with both numeric and text columns to see charts.")

                if len(numeric_cols) >= 2:
                    st.markdown("**🌡 Correlation Heatmap**")
                    corr = df1[numeric_cols].corr().round(2)
                    st.plotly_chart(
                        px.imshow(corr, text_auto=True,
                                  color_continuous_scale="RdBu_r",
                                  title="Correlation Heatmap"),
                        use_container_width=True,
                    )
                elif numeric_cols:
                    st.info("Need at least 2 numeric columns for a correlation heatmap.")

            # ── JOIN Section ───────────────────
            if df2 is not None:
                with st.expander(f"🔗 JOIN with '{st.session_state.uploaded_filename2}'"):
                    st.success(f"File 2 loaded: {len(df2)} rows × {len(df2.columns)} columns")
                    st.dataframe(df2.head(5), use_container_width=True)

                    join_options = {
                        "INNER — Match only":               ("inner", "Returns only rows that match in BOTH files."),
                        "LEFT  — Left full + matched right": ("left",  "Returns ALL rows from File 1 + matched rows from File 2."),
                        "RIGHT — Right full + matched left": ("right", "Returns ALL rows from File 2 + matched rows from File 1."),
                        "FULL  — Everything":               ("outer", "Returns ALL rows from BOTH files, fills NaN where no match."),
                        "CROSS — All combinations":         ("cross", "Returns every combination of rows from both files (no join key needed)."),
                        "SELF  — File 1 with itself":       ("self",  "Joins File 1 with itself to find related rows within same dataset."),
                    }

                    common = list(set(columns) & set(df2.columns.tolist()))

                    jt_label = st.selectbox("Join type:", list(join_options.keys()), key="jtype")
                    how, jt_desc = join_options[jt_label]
                    st.info(f"ℹ️ **{jt_label.split('—')[0].strip()}:** {jt_desc}")

                    # CROSS and SELF don't need a join column
                    if how in ("cross", "self"):
                        jc = None
                    else:
                        if common:
                            jc = st.selectbox("Join on column:", common, key="jcol")
                        else:
                            st.warning("⚠️ No common columns found between the two files.")
                            jc = None

                    if st.button("🔗 Run JOIN"):
                        try:
                            if how == "self":
                                # SELF JOIN — join df1 with itself
                                if not common:
                                    st.error("Need at least one common column for SELF JOIN.")
                                else:
                                    jc_self = common[0]
                                    dfj = df1.merge(df1, on=jc_self, how="inner", suffixes=("_A", "_B"))
                                    jsql = (
                                        f'SELECT a.*, b.* FROM {st.session_state.uploaded_filename} a '
                                        f'INNER JOIN {st.session_state.uploaded_filename} b ON a."{jc_self}" = b."{jc_self}"'
                                    )
                                    st.code(jsql, language="sql")
                                    st.success(f"✅ SELF JOIN done! {len(dfj)} rows × {len(dfj.columns)} columns")
                                    st.dataframe(dfj, use_container_width=True)
                                    st.download_button("⬇ Download JOIN Result", dfj.to_csv(index=False).encode(), "join_result.csv", "text/csv")

                            elif how == "cross":
                                # CROSS JOIN — no key needed
                                df1_tmp = df1.copy()
                                df2_tmp = df2.copy()
                                df1_tmp["_cross_key"] = 1
                                df2_tmp["_cross_key"] = 1
                                dfj = df1_tmp.merge(df2_tmp, on="_cross_key", suffixes=("_file1", "_file2")).drop(columns=["_cross_key"])
                                jsql = f"SELECT * FROM {st.session_state.uploaded_filename} CROSS JOIN {st.session_state.uploaded_filename2}"
                                st.code(jsql, language="sql")
                                st.warning(f"⚠️ CROSS JOIN produces {len(dfj)} rows — be careful with large files!")
                                st.success(f"✅ CROSS JOIN done! {len(dfj)} rows × {len(dfj.columns)} columns")
                                st.dataframe(dfj.head(500), use_container_width=True)
                                if len(dfj) > 500:
                                    st.caption("Showing first 500 rows only.")
                                st.download_button("⬇ Download JOIN Result", dfj.to_csv(index=False).encode(), "join_result.csv", "text/csv")

                            elif jc:
                                # INNER / LEFT / RIGHT / FULL
                                cols1 = set(df1.columns.tolist()) - {jc}
                                cols2 = set(df2.columns.tolist()) - {jc}
                                duplicate_cols = cols1 & cols2

                                dfj = df1.merge(df2, on=jc, how=how, suffixes=("_file1", "_file2"))

                                join_name = jt_label.split("—")[0].strip()
                                jsql = (
                                    f"SELECT * FROM {st.session_state.uploaded_filename} "
                                    f"{join_name} JOIN {st.session_state.uploaded_filename2} ON "
                                    f'{st.session_state.uploaded_filename}."{jc}" = {st.session_state.uploaded_filename2}."{jc}"'
                                )
                                st.code(jsql, language="sql")

                                if duplicate_cols:
                                    renamed = [f"`{c}` → `{c}_file1`, `{c}_file2`" for c in sorted(duplicate_cols)]
                                    st.info(
                                        f"ℹ️ {len(duplicate_cols)} duplicate column(s) renamed: "
                                        + " | ".join(renamed[:5])
                                        + (" | ..." if len(renamed) > 5 else "")
                                    )

                                st.success(f"✅ {join_name} JOIN done! {len(dfj)} rows × {len(dfj.columns)} columns")
                                st.dataframe(dfj, use_container_width=True)
                                st.download_button("⬇ Download JOIN Result", dfj.to_csv(index=False).encode(), "join_result.csv", "text/csv")

                            else:
                                st.error("Please select a join column.")

                        except Exception as e:
                            st.error(f"JOIN error: {e}")

            st.markdown("---")

            # ── Quick Suggestion Buttons ───────
            st.subheader("💬 Ask a Query in Plain English")
            suggestions = ["show all data"]
            if numeric_cols:
                suggestions += [
                    f"average {numeric_cols[0]}",
                    f"maximum {numeric_cols[0]}",
                    "count records",
                ]
            if cat_cols:
                suggestions.append(f"show distinct {cat_cols[0]}")
            if len(columns) >= 2:
                suggestions.append(f"show {columns[0]} and {columns[1]}")

            st.markdown("**Quick suggestions:**")
            sc = st.columns(min(len(suggestions), 5))
            for i, s in enumerate(suggestions[:5]):
                if sc[i].button(s, key=f"sug_{i}"):
                    st.session_state["file_query_prefill"] = s

            # ── Query Form ─────────────────────
            with st.form("query_form", clear_on_submit=True):
                placeholder = "e.g. show top 10 students where marks > 70 order by name"
                uq = st.text_input(
                    "Type your query in plain English:",
                    value=st.session_state.get("file_query_prefill", ""),
                    placeholder=placeholder,
                )
                fc1, fc2 = st.columns([3, 1])
                run_btn  = fc1.form_submit_button("🚀 Run Query")
                save_btn = fc2.form_submit_button("⭐ Save Query")
                if run_btn or save_btn:
                    st.session_state["file_query_prefill"] = ""

            # ── Query Execution ────────────────
            if (run_btn or save_btn) and uq:
                sql_query = None
                ai_used   = False

                with st.spinner("🤖 Generating SQL..."):
                    sql_query, err = ask_claude_sql(
                        uq, columns, "uploaded_data",
                        df1.head(3).to_string(index=False),
                    )
                if err:
                    st.warning(f"AI unavailable ({err}). Falling back to regex mode.")
                    sql_query = None
                else:
                    ai_used = True

                if sql_query is None:
                    sql_query, status = regex_to_sql(uq, columns, numeric_cols, "uploaded_data")
                    if status == "blocked":
                        st.error("🚫 Forbidden keyword detected. Only SELECT queries are allowed.")
                        sql_query = None

                if sql_query:
                    st.code(sql_query, language="sql")
                    if ai_used:
                        st.caption("🤖 Generated by Claude AI")

                    if save_btn:
                        save_query(st.session_state.username, uq[:50], uq, sql_query)
                        st.success("⭐ Query saved to Saved Queries!")

                    log_activity(st.session_state.username, uq, sql_query)
                    st.session_state.query_history.append({
                        "nl":  uq,
                        "sql": sql_query,
                        "time": datetime.now().strftime("%H:%M:%S"),
                    })

                    conn = get_conn()
                    try:
                        df_r = pd.read_sql_query(sql_query, conn)
                        conn.close()
                        st.dataframe(df_r, use_container_width=True)

                        # Chart from results
                        if len(df_r) > 1 and df_r.select_dtypes(include="number").shape[1] > 0:
                            rnum = df_r.select_dtypes(include="number").columns[0]
                            rlbl = [c for c in df_r.columns if c != rnum]
                            if rlbl:
                                ct  = st.selectbox(
                                    "📊 Visualize results as:",
                                    ["None", "Bar", "Pie", "Line", "Scatter"],
                                    key="result_chart_type",
                                )
                                fig = None
                                if ct == "Bar":
                                    fig = px.bar(df_r,     x=rlbl[0], y=rnum, color=rnum,
                                                 color_continuous_scale="Teal")
                                elif ct == "Pie":
                                    fig = px.pie(df_r,     names=rlbl[0], values=rnum)
                                elif ct == "Line":
                                    fig = px.line(df_r,    x=rlbl[0], y=rnum, markers=True)
                                elif ct == "Scatter":
                                    fig = px.scatter(df_r, x=rlbl[0], y=rnum)

                                if fig:
                                    st.plotly_chart(fig, use_container_width=True)
                                    try:
                                        st.download_button(
                                            "📷 Download Chart (PNG)",
                                            fig.to_image(format="png"),
                                            "chart.png",
                                            "image/png",
                                        )
                                    except Exception:
                                        st.caption(
                                            "💡 Install `kaleido` for PNG export: "
                                            "`pip install kaleido`"
                                        )

                        st.download_button(
                            "⬇ Download Results (CSV)",
                            df_r.to_csv(index=False).encode(),
                            "results.csv",
                            "text/csv",
                        )

                        # Quick save after running
                        if run_btn and not save_btn:
                            if st.button("⭐ Save this query"):
                                save_query(st.session_state.username, uq[:50], uq, sql_query)
                                st.success("Saved!")

                    except Exception as e:
                        conn.close()
                        st.error(f"SQL Error: {e}")
                        # AI auto-fix
                        with st.spinner("🤖 Attempting to fix the query..."):
                            fix, _ = ask_claude_sql(
                                f"Fix this SQL that failed with error '{e}':\n{sql_query}",
                                columns,
                            )
                        if fix:
                            st.info("🔧 Suggested fixed query:")
                            st.code(fix, language="sql")

                elif not sql_query:
                    st.error("Could not generate SQL. Please try rephrasing your query.")