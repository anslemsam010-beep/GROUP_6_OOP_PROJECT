from accounts import (
    DepositRequest,
    FixedSavingsAccount,
    RegularSavingsAccount,
    WithdrawalRequest,
    normalize_amount,
)
from database import connect
from validation import hash_password


def _require(user, *roles):
    if user.get("role") not in roles:
        raise PermissionError("You are not authorized to perform this operation.")


class ManagementService:
    @staticmethod
    def register_student(username, password, full_name, student_number, email, phone, actor):
        _require(actor, "administrator")
        values = [
            "" if value is None else str(value).strip()
            for value in (username, full_name, student_number, email)
        ]
        if not all(values):
            raise ValueError("Username, full name, student number and email are required.")
        if "@" not in values[3] or "." not in values[3].split("@")[-1]:
            raise ValueError("Enter a valid email address.")
        password_hash = hash_password(password)
        with connect() as con:
            cur = con.execute(
                "INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                (values[0], password_hash, "student"),
            )
            student = con.execute(
                """INSERT INTO students(user_id,full_name,student_number,email,phone)
                   VALUES(?,?,?,?,?)""",
                (
                    cur.lastrowid,
                    values[1],
                    values[2],
                    values[3],
                    "" if phone is None else str(phone).strip(),
                ),
            )
            con.execute(
                "INSERT INTO audit_logs(user_id,action,details) VALUES(?,?,?)",
                (actor["id"], "Student registered by administrator", f"Student ID {student.lastrowid}"),
            )
            return student.lastrowid

    @staticmethod
    def review_student(student_id, decision, actor):
        _require(actor, "administrator")
        if decision not in ("approved", "rejected"):
            raise ValueError("Invalid registration decision.")
        with connect() as con:
            row = con.execute("SELECT id FROM students WHERE id=?", (student_id,)).fetchone()
            if not row:
                raise ValueError("Student record not found.")
            con.execute(
                "UPDATE students SET registration_status=? WHERE id=?",
                (decision, student_id),
            )
            con.execute(
                "INSERT INTO audit_logs(user_id,action,details) VALUES(?,?,?)",
                (actor["id"], "Student registration " + decision, f"Student ID {student_id}"),
            )

    @staticmethod
    def open_account(student_id, account_type, actor):
        _require(actor, "administrator")
        if account_type not in ("regular", "fixed"):
            raise ValueError("Choose a valid account type.")
        with connect() as con:
            student = con.execute(
                """SELECT * FROM students
                   WHERE id=? AND registration_status='approved'""",
                (student_id,),
            ).fetchone()
            if not student:
                raise ValueError("Only approved students can receive an account.")
            if con.execute(
                "SELECT 1 FROM accounts WHERE student_id=? AND status='active'",
                (student_id,),
            ).fetchone():
                raise ValueError("This student already has an active account.")
            sequence = con.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] + 1
            number = f"SSM{student_id:05d}{sequence:05d}"
            con.execute(
                "INSERT INTO accounts(student_id,account_number,account_type) VALUES(?,?,?)",
                (student_id, number, account_type),
            )
            con.execute(
                "INSERT INTO audit_logs(user_id,action,details) VALUES(?,?,?)",
                (actor["id"], "Account opened", f"{number} for student {student_id}"),
            )
            return number

    @staticmethod
    def create_treasurer(username, password, actor):
        _require(actor, "administrator")
        username = "" if username is None else str(username).strip()
        if not username:
            raise ValueError("Username is required.")
        password_hash = hash_password(password)
        with connect() as con:
            con.execute(
                "INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                (username, password_hash, "treasurer"),
            )

    @staticmethod
    def pending_students():
        with connect() as con:
            return con.execute(
                """SELECT s.*,u.username FROM students s JOIN users u ON u.id=s.user_id
                   WHERE s.registration_status='pending' ORDER BY s.id DESC"""
            ).fetchall()

    @staticmethod
    def students():
        with connect() as con:
            return con.execute(
                """SELECT s.*,u.username,
                   (SELECT account_number FROM accounts a
                    WHERE a.student_id=s.id AND a.status='active' LIMIT 1) account_number,
                   (SELECT balance FROM accounts a
                    WHERE a.student_id=s.id AND a.status='active' LIMIT 1) balance
                   FROM students s JOIN users u ON u.id=s.user_id ORDER BY s.id DESC"""
            ).fetchall()

    @staticmethod
    def summary():
        with connect() as con:
            return {
                "students": con.execute(
                    "SELECT COUNT(*) FROM students WHERE registration_status='approved'"
                ).fetchone()[0],
                "accounts": con.execute(
                    "SELECT COUNT(*) FROM accounts WHERE status='active'"
                ).fetchone()[0],
                "savings": con.execute(
                    "SELECT COALESCE(SUM(balance),0) FROM accounts WHERE status='active'"
                ).fetchone()[0],
                "pending": con.execute(
                    "SELECT COUNT(*) FROM requests WHERE status='pending'"
                ).fetchone()[0],
            }


class TransactionService:
    @staticmethod
    def student_accounts(user_id):
        with connect() as con:
            return con.execute(
                """SELECT a.*,s.full_name FROM accounts a
                   JOIN students s ON s.id=a.student_id
                   WHERE s.user_id=? AND s.registration_status='approved'
                   AND a.status='active'""",
                (user_id,),
            ).fetchall()

    @staticmethod
    def submit_request(user_id, account_id, kind, amount, note=""):
        amount = normalize_amount(amount)
        if amount <= 0:
            raise ValueError("Amount must be greater than zero.")
        if kind not in ("deposit", "withdrawal"):
            raise ValueError("Invalid request type.")
        with connect() as con:
            account = con.execute(
                """SELECT a.*,s.id AS sid FROM accounts a
                   JOIN students s ON s.id=a.student_id
                   WHERE a.id=? AND s.user_id=? AND s.registration_status='approved'
                   AND a.status='active'""",
                (account_id, user_id),
            ).fetchone()
            if not account:
                raise PermissionError("You cannot access this account.")
            if kind == "withdrawal" and account["account_type"] == "fixed":
                raise ValueError("Fixed savings accounts do not permit withdrawals.")
            if kind == "withdrawal" and amount > account["balance"]:
                raise ValueError("Requested withdrawal exceeds the current balance.")
            con.execute(
                """INSERT INTO requests(student_id,account_id,request_type,amount,note)
                   VALUES(?,?,?,?,?)""",
                (account["sid"], account_id, kind, amount, str(note).strip()),
            )

    @staticmethod
    def requests():
        with connect() as con:
            return con.execute(
                """SELECT r.*,s.full_name,s.student_number,a.account_number
                   FROM requests r JOIN students s ON s.id=r.student_id
                   JOIN accounts a ON a.id=r.account_id ORDER BY r.id DESC"""
            ).fetchall()

    @staticmethod
    def review_request(request_id, decision, actor):
        if actor.get("role") not in ("administrator", "treasurer"):
            raise PermissionError("Management access required.")
        if decision not in ("approved", "rejected"):
            raise ValueError("Invalid decision.")
        with connect() as con:
            request = con.execute(
                "SELECT * FROM requests WHERE id=?", (request_id,)
            ).fetchone()
            if not request or request["status"] != "pending":
                raise ValueError("Request not found or already reviewed.")
            if decision == "approved":
                row = con.execute(
                    "SELECT * FROM accounts WHERE id=? AND status='active'",
                    (request["account_id"],),
                ).fetchone()
                if not row:
                    raise ValueError("Account is not active.")
                account_type = (
                    FixedSavingsAccount
                    if row["account_type"] == "fixed"
                    else RegularSavingsAccount
                )
                account = account_type(row["account_number"], row["balance"])
                operation = (
                    DepositRequest(request["amount"])
                    if request["request_type"] == "deposit"
                    else WithdrawalRequest(request["amount"])
                )
                new_balance = operation.apply(account)
                con.execute(
                    "UPDATE accounts SET balance=? WHERE id=?",
                    (new_balance, row["id"]),
                )
                con.execute(
                    """INSERT INTO transactions(
                         account_id,request_id,transaction_type,amount,balance_after,recorded_by
                       ) VALUES(?,?,?,?,?,?)""",
                    (
                        row["id"],
                        request_id,
                        request["request_type"],
                        request["amount"],
                        new_balance,
                        actor["id"],
                    ),
                )
            con.execute(
                """UPDATE requests SET status=?,reviewed_by=?,
                   reviewed_at=CURRENT_TIMESTAMP WHERE id=?""",
                (decision, actor["id"], request_id),
            )
            con.execute(
                "INSERT INTO audit_logs(user_id,action,details) VALUES(?,?,?)",
                (actor["id"], "Transaction request " + decision, f"Request ID {request_id}"),
            )

    @staticmethod
    def my_requests(user_id):
        with connect() as con:
            return con.execute(
                """SELECT r.*,a.account_number FROM requests r
                   JOIN students s ON s.id=r.student_id
                   JOIN accounts a ON a.id=r.account_id
                   WHERE s.user_id=? ORDER BY r.id DESC""",
                (user_id,),
            ).fetchall()

    @staticmethod
    def my_transactions(user_id):
        with connect() as con:
            return con.execute(
                """SELECT t.*,a.account_number FROM transactions t
                   JOIN accounts a ON a.id=t.account_id
                   JOIN students s ON s.id=a.student_id
                   WHERE s.user_id=? ORDER BY t.id DESC""",
                (user_id,),
            ).fetchall()

    @staticmethod
    def all_transactions():
        with connect() as con:
            return con.execute(
                """SELECT t.*,a.account_number,s.full_name,u.username recorded_by_name
                   FROM transactions t JOIN accounts a ON a.id=t.account_id
                   JOIN students s ON s.id=a.student_id
                   JOIN users u ON u.id=t.recorded_by ORDER BY t.id DESC"""
            ).fetchall()
