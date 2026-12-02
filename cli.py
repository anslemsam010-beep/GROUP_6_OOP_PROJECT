"""Interactive terminal interface for the savings management system."""

import getpass
import sqlite3

from bank import ManagementService, TransactionService
from database import connect, initialize_database
from users import AuthService


class TerminalApp:
    def __init__(self, input_fn=None, password_fn=None, output_fn=None):
        self._input = input if input_fn is None else input_fn
        self._password = getpass.getpass if password_fn is None else password_fn
        self._output = print if output_fn is None else output_fn

    def _write(self, message=""):
        self._output(message)

    def _menu(self, title, options):
        self._write(f"\n{title}")
        for key, label in options:
            self._write(f"  {key}. {label}")
        return self._input("Choose an option: ").strip()

    def _read_integer(self, prompt):
        while True:
            value = self._input(prompt).strip()
            try:
                return int(value)
            except ValueError:
                self._write("Enter a whole number.")

    def _run_action(self, action):
        try:
            return True, action()
        except (ValueError, PermissionError, sqlite3.Error) as error:
            self._write(f"Error: {error}")
            return False, None

    def _show_records(self, title, records, columns):
        self._write(f"\n{title}")
        if not records:
            self._write("No records found.")
            return
        for record in records:
            values = []
            for column in columns:
                value = record[column]
                if column in ("balance", "amount", "balance_after") and value is not None:
                    value = f"UGX {float(value):,.2f}"
                values.append(f"{column.replace('_', ' ').title()}: {value}")
            self._write(" | ".join(values))

    def _register_student(self, actor=None):
        self._write("\nStudent registration")
        username = self._input("Username: ").strip()
        password = self._password("Password (at least 8 characters): ")
        full_name = self._input("Full name: ").strip()
        student_number = self._input("Student number: ").strip()
        email = self._input("Email: ").strip()
        phone = self._input("Phone (optional): ").strip()

        if actor is None:
            action = lambda: AuthService.register_student(
                username, password, full_name, student_number, email, phone
            )
        else:
            action = lambda: ManagementService.register_student(
                username, password, full_name, student_number, email, phone, actor
            )

        success, _ = self._run_action(action)
        if success:
            self._write(
                "Registration submitted. An administrator must approve it before sign-in."
            )

    def _login(self):
        username = self._input("Username: ").strip()
        password = self._password("Password: ")
        success, user = self._run_action(lambda: AuthService.login(username, password))
        if not success:
            return
        if not user:
            self._write("Sign-in failed: incorrect username/password or inactive account.")
            return

        if user["role"] == "student":
            success, registration = self._run_action(
                lambda: self._student_registration_status(user["id"])
            )
            if not success:
                return
            if registration != "approved":
                self._write("Sign-in unavailable: student registration is not approved.")
                return

        self._write(f"Signed in as {user['username']} ({user['role']}).")
        menus = {
            "student": self._student_menu,
            "administrator": self._administrator_menu,
            "treasurer": self._treasurer_menu,
        }
        menu = menus.get(user["role"])
        if menu is None:
            self._write("This account has an unsupported role.")
            return
        menu(user)

    @staticmethod
    def _student_registration_status(user_id):
        with connect() as connection:
            row = connection.execute(
                "SELECT registration_status FROM students WHERE user_id=?",
                (user_id,),
            ).fetchone()
        return row["registration_status"] if row else None

    def _student_menu(self, user):
        options = (
            ("1", "Dashboard and accounts"),
            ("2", "Request a deposit"),
            ("3", "Request a withdrawal"),
            ("4", "View my requests"),
            ("5", "View my completed transactions"),
            ("6", "View my profile"),
            ("0", "Sign out"),
        )
        actions = {
            "1": lambda: self._student_dashboard(user),
            "2": lambda: self._submit_request(user, "deposit"),
            "3": lambda: self._submit_request(user, "withdrawal"),
            "4": lambda: self._student_requests(user),
            "5": lambda: self._student_transactions(user),
            "6": lambda: self._profile(user),
        }
        self._menu_loop("Student menu", options, actions)

    def _administrator_menu(self, user):
        options = (
            ("1", "System summary"),
            ("2", "List students"),
            ("3", "Review student registrations"),
            ("4", "Register a student"),
            ("5", "Open a savings account"),
            ("6", "Review transaction requests"),
            ("7", "View transaction history"),
            ("8", "Create a treasurer account"),
            ("0", "Sign out"),
        )
        actions = {
            "1": self._system_summary,
            "2": self._student_records,
            "3": lambda: self._review_student_registration(user),
            "4": lambda: self._register_student(user),
            "5": lambda: self._open_account(user),
            "6": lambda: self._review_transaction_request(user),
            "7": self._transaction_history,
            "8": lambda: self._create_treasurer(user),
        }
        self._menu_loop("Administrator menu", options, actions)

    def _treasurer_menu(self, user):
        options = (
            ("1", "List transaction requests"),
            ("2", "Review a transaction request"),
            ("3", "View transaction history"),
            ("0", "Sign out"),
        )
        actions = {
            "1": self._transaction_requests,
            "2": lambda: self._review_transaction_request(user),
            "3": self._transaction_history,
        }
        self._menu_loop("Treasurer menu", options, actions)

    def _menu_loop(self, title, options, actions):
        valid_choices = {key for key, _ in options}
        while True:
            choice = self._menu(title, options)
            if choice == "0":
                self._write("Signed out.")
                return
            if choice not in valid_choices:
                self._write("Choose one of the listed options.")
                continue
            action = actions.get(choice)
            if action is not None:
                action()

    def _student_dashboard(self, user):
        success, accounts = self._run_action(
            lambda: TransactionService.student_accounts(user["id"])
        )
        if not success:
            return
        success, requests = self._run_action(
            lambda: TransactionService.my_requests(user["id"])
        )
        if not success:
            return
        total_savings = sum(float(account["balance"]) for account in accounts)
        pending = sum(1 for request in requests if request["status"] == "pending")
        self._write(f"\nDashboard for {user['username']}")
        self._write(f"Total savings: UGX {total_savings:,.2f}")
        self._write(f"Pending requests: {pending}")
        self._show_records(
            "Active accounts",
            accounts,
            ("id", "account_number", "account_type", "balance", "status"),
        )
        if not accounts:
            self._write("Management has not opened an account for you yet.")

    def _submit_request(self, user, kind):
        success, accounts = self._run_action(
            lambda: TransactionService.student_accounts(user["id"])
        )
        if not success:
            return
        if not accounts:
            self._write("No active account is available. Contact an administrator.")
            return
        self._show_records(
            "Your active accounts",
            accounts,
            ("id", "account_number", "account_type", "balance"),
        )
        account_id = self._read_integer("Account ID: ")
        amount = self._input("Amount (UGX): ").strip()
        note = self._input("Note (optional): ").strip()
        success, _ = self._run_action(
            lambda: TransactionService.submit_request(
                user["id"], account_id, kind, amount, note
            )
        )
        if success:
            self._write(
                "Request submitted. Your balance will change only after approval."
            )

    def _student_requests(self, user):
        success, records = self._run_action(
            lambda: TransactionService.my_requests(user["id"])
        )
        if success:
            self._show_records(
                "Your requests",
                records,
                ("id", "account_number", "request_type", "amount", "status", "created_at"),
            )

    def _student_transactions(self, user):
        success, records = self._run_action(
            lambda: TransactionService.my_transactions(user["id"])
        )
        if success:
            self._show_records(
                "Your completed transactions",
                records,
                ("id", "account_number", "transaction_type", "amount", "balance_after"),
            )

    def _profile(self, user):
        def query_profile():
            with connect() as connection:
                return connection.execute(
                    """SELECT u.username,u.role,u.active,u.created_at,
                              s.full_name,s.student_number,s.email,s.phone,
                              s.registration_status
                       FROM users u LEFT JOIN students s ON s.user_id=u.id
                       WHERE u.id=?""",
                    (user["id"],),
                ).fetchone()

        success, profile = self._run_action(query_profile)
        if success and profile:
            self._show_records(
                "Profile",
                (profile,),
                (
                    "username",
                    "role",
                    "active",
                    "full_name",
                    "student_number",
                    "email",
                    "phone",
                    "registration_status",
                    "created_at",
                ),
            )

    def _system_summary(self):
        success, summary = self._run_action(ManagementService.summary)
        if success:
            self._write("\nSystem summary")
            self._write(f"Approved students: {summary['students']}")
            self._write(f"Active accounts: {summary['accounts']}")
            self._write(f"Total savings: UGX {summary['savings']:,.2f}")
            self._write(f"Pending transaction requests: {summary['pending']}")

    def _student_records(self):
        success, records = self._run_action(ManagementService.students)
        if success:
            self._show_records(
                "Student records",
                records,
                (
                    "id",
                    "username",
                    "full_name",
                    "student_number",
                    "email",
                    "registration_status",
                    "account_number",
                    "balance",
                ),
            )

    def _review_student_registration(self, actor):
        success, students = self._run_action(ManagementService.pending_students)
        if not success:
            return
        self._show_records(
            "Pending student registrations",
            students,
            ("id", "username", "full_name", "student_number", "email"),
        )
        if not students:
            return
        student_id = self._read_integer("Student ID to review: ")
        decision = self._menu(
            "Registration decision",
            (("1", "Approve"), ("2", "Reject"), ("0", "Cancel")),
        )
        if decision == "0":
            return
        if decision not in ("1", "2"):
            self._write("Choose 1, 2, or 0.")
            return
        status = "approved" if decision == "1" else "rejected"
        success, _ = self._run_action(
            lambda: ManagementService.review_student(student_id, status, actor)
        )
        if success:
            self._write(f"Student registration {status}.")

    def _open_account(self, actor):
        success, students = self._run_action(ManagementService.students)
        if not success:
            return
        eligible = [
            student
            for student in students
            if student["registration_status"] == "approved"
            and not student["account_number"]
        ]
        self._show_records(
            "Approved students without an active account",
            eligible,
            ("id", "username", "full_name", "student_number"),
        )
        if not eligible:
            return
        student_id = self._read_integer("Student ID: ")
        account_type = self._menu(
            "Account type",
            (("1", "Regular savings"), ("2", "Fixed savings"), ("0", "Cancel")),
        )
        if account_type == "0":
            return
        if account_type not in ("1", "2"):
            self._write("Choose 1, 2, or 0.")
            return
        account_type = "regular" if account_type == "1" else "fixed"
        success, account_number = self._run_action(
            lambda: ManagementService.open_account(student_id, account_type, actor)
        )
        if success:
            self._write(f"Account opened: {account_number}")

    def _transaction_requests(self):
        success, records = self._run_action(TransactionService.requests)
        if success:
            self._show_records(
                "Transaction requests",
                records,
                (
                    "id",
                    "full_name",
                    "student_number",
                    "account_number",
                    "request_type",
                    "amount",
                    "status",
                ),
            )

    def _review_transaction_request(self, actor):
        success, requests = self._run_action(TransactionService.requests)
        if not success:
            return
        pending = [request for request in requests if request["status"] == "pending"]
        self._show_records(
            "Pending transaction requests",
            pending,
            (
                "id",
                "full_name",
                "student_number",
                "account_number",
                "request_type",
                "amount",
            ),
        )
        if not pending:
            return
        request_id = self._read_integer("Request ID to review: ")
        decision = self._menu(
            "Transaction decision",
            (("1", "Approve"), ("2", "Reject"), ("0", "Cancel")),
        )
        if decision == "0":
            return
        if decision not in ("1", "2"):
            self._write("Choose 1, 2, or 0.")
            return
        status = "approved" if decision == "1" else "rejected"
        success, _ = self._run_action(
            lambda: TransactionService.review_request(request_id, status, actor)
        )
        if success:
            self._write(f"Transaction request {status}.")

    def _transaction_history(self):
        success, records = self._run_action(TransactionService.all_transactions)
        if success:
            self._show_records(
                "Transaction history",
                records,
                (
                    "id",
                    "full_name",
                    "account_number",
                    "transaction_type",
                    "amount",
                    "balance_after",
                    "recorded_by_name",
                    "created_at",
                ),
            )

    def _create_treasurer(self, actor):
        username = self._input("Treasurer username: ").strip()
        password = self._password("Treasurer password (at least 8 characters): ")
        success, _ = self._run_action(
            lambda: ManagementService.create_treasurer(username, password, actor)
        )
        if success:
            self._write("Treasurer account created.")

    def run(self):
        initialize_database()
        AuthService.ensure_default_admin()
        self._write("Student Savings Management System - Terminal")
        self._write("Default administrator: admin / Admin@12345")
        try:
            while True:
                choice = self._menu(
                    "Main menu",
                    (
                        ("1", "Sign in"),
                        ("2", "Register as a student"),
                        ("0", "Exit"),
                    ),
                )
                if choice == "0":
                    self._write("Goodbye.")
                    return
                if choice == "1":
                    self._login()
                elif choice == "2":
                    self._register_student()
                else:
                    self._write("Choose 1, 2, or 0.")
        except (EOFError, KeyboardInterrupt):
            self._write("\nTerminal session ended.")
