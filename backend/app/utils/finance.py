def calculate_emi(principal: float, annual_rate: float, tenure_months: int) -> float:
    """Calculate the monthly EMI for an annual percentage interest rate."""
    if principal <= 0:
        raise ValueError("principal must be greater than zero")
    if annual_rate < 0:
        raise ValueError("annual_rate must not be negative")
    if tenure_months <= 0:
        raise ValueError("tenure_months must be greater than zero")

    monthly_rate = annual_rate / (12 * 100)
    if monthly_rate == 0:
        return round(principal / tenure_months, 2)

    growth_factor = (1 + monthly_rate) ** tenure_months
    emi = principal * monthly_rate * growth_factor / (growth_factor - 1)
    return round(emi, 2)
