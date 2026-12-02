class Person(ABC):
    def _init_(self, full_name, person_id=None):
        name = "" if full_name is None else str(full_name).strip()
        if not name:
            raise ValueError("Full name cannot be empty.")
        self._full_name = name
        self._person_id = person_id

    @property
    def full_name(self):
        return self._full_name

    @property
    def person_id(self):
        return self._person_id

    @abstractmethod
    def describe_role(self):
        """Return a human-readable description of this person's system role."""
        raise NotImplementedError


class Student(Person):
    def _init_(self, full_name, student_number, person_id=None):
        super()._init_(full_name, person_id)
        number = "" if student_number is None else str(student_number).strip()
        if not number:
            raise ValueError("Student number cannot be empty.")
        self._student_number = number

    @property
    def student_number(self):
        return self._student_number

    def describe_role(self):
        return "Student"


class Staff(Person):
    def _init_(self, full_name, username, person_id=None):
        super()._init_(full_name, person_id)
        username = "" if username is None else str(username).strip()
        if not username:
            raise ValueError("Username cannot be empty.")
        self._username = username

    @property
    def username(self):
        return self._username


class Administrator(Staff):
    def describe_role(self):
        return "Administrator"


class Treasurer(Staff):
    def describe_role(self):
        return "Treasurer"


class AuthService:
    @staticmethod
    def ensure_default_admin():
        with connect() as con:
            row = con.execute("SELECT id FROM users WHERE username='admin'").fetchone()
            if not row:
                con.execute(
                    "INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",
                    ("admin", hash_password("Admin@12345"), "administrator"),
                )

    @staticmethod
    def login(username, password):
        with connect() as con:
            row = con.execute(
                "SELECT * FROM users WHERE username=? AND active=1",
                (str(username).strip(),),
            ).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                return None
            return dict(row)

    @staticmethod
    def register_student(
        username, password, full_name, student_number, email, phone=""
    ):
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
            con.execute(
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