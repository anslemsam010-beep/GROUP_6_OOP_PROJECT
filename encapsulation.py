from accounts import RegularSavingsAccount


def main():
    account = RegularSavingsAccount("DEMO-001", 100)
    print(f"Starting balance: {account.balance:.2f}")
    print(f"Balance after deposit: {account.deposit(25):.2f}")

    try:
        account.balance = -1
    except AttributeError:
        print("Balance is read-only; change it through deposit() or withdraw().")

    try:
        account.withdraw(200)
    except ValueError as error:
        print(f"Invalid operation rejected: {error}")


if __name__ == "__main__":
    main()