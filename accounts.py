import math
from abc import ABC, abstractmethod


def normalize_amount(value):
    if isinstance(value, bool):
        raise ValueError("Amount must be a number.")
    try:
        amount = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError("Amount must be a number.") from error
    if not math.isfinite(amount):
        raise ValueError("Amount must be finite.")
    if amount < 0:
        raise ValueError("Amount cannot be negative.")
    return round(amount, 2)


class Account(ABC):
    def __init__(self, account_number, balance=0):
        if account_number is None or not str(account_number).strip():
            raise ValueError("Account number cannot be empty.")
        self._account_number = str(account_number)
        self._balance = normalize_amount(balance)

    @property
    def account_number(self):
        return self._account_number

    @property
    def balance(self):
        return self._balance

    def deposit(self, amount):
        amount = normalize_amount(amount)
        if amount <= 0:
            raise ValueError("Deposit must be greater than zero.")
        self._balance = normalize_amount(self._balance + amount)
        return self._balance

    def withdraw(self, amount):
        amount = normalize_amount(amount)
        if amount <= 0:
            raise ValueError("Withdrawal must be greater than zero.")
        if not self.can_withdraw():
            raise ValueError("Withdrawals are not permitted on this account.")
        if amount > self._balance:
            raise ValueError("Insufficient funds.")
        self._balance = round(self._balance - amount, 2)
        return self._balance

    @abstractmethod
    def can_withdraw(self):
        raise NotImplementedError


class RegularSavingsAccount(Account):
    def can_withdraw(self):
        return True


class FixedSavingsAccount(Account):
    def can_withdraw(self):
        return False


class TransactionRequest(ABC):
    def __init__(self, amount):
        self._amount = normalize_amount(amount)
        if self._amount <= 0:
            raise ValueError("Transaction amount must be greater than zero.")

    @property
    def amount(self):
        return self._amount

    @abstractmethod
    def apply(self, account):
        """Apply this request to an account and return its new balance."""
        raise NotImplementedError


class DepositRequest(TransactionRequest):
    def apply(self, account):
        return account.deposit(self.amount)


class WithdrawalRequest(TransactionRequest):
    def apply(self, account):
        return account.withdraw(self.amount)
