"""Standard chart of accounts used by the spread.

Every account has a code, a display name, the statement it belongs to, a
balance side (used by sign checks) and two label lists:

* ``train`` - wording the mapper knows (rules + fuzzy reference set)
* ``heldout`` - wording the mapper never sees; used only to measure accuracy
  and sprinkled into some generated PDFs to simulate real-world variety.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Account:
    code: str
    name: str
    statement: str  # "IS" or "BS"
    kind: str  # "income", "expense", "asset", "liability", "equity", "subtotal"
    section: str = ""  # current / noncurrent for balance sheet items
    train: tuple[str, ...] = field(default_factory=tuple)
    heldout: tuple[str, ...] = field(default_factory=tuple)


ACCOUNTS: list[Account] = [
    # ---------------- income statement ----------------
    Account("IS.REV", "Revenue", "IS", "income", train=(
        "Revenue", "Net sales", "Sales", "Total revenue", "Turnover", "Net revenue",
        "Revenues", "Sales revenue", "Operating revenue"),
        heldout=("Revenue from contracts with customers", "Gross sales less returns",
                 "Net turnover", "Total net sales", "Income from sales")),
    Account("IS.COGS", "Cost of goods sold", "IS", "expense", train=(
        "Cost of goods sold", "Cost of sales", "COGS", "Cost of revenue",
        "Cost of products sold", "Direct costs"),
        heldout=("Cost of revenues", "Costs of goods and services sold",
                 "Direct cost of sales", "Cost of merchandise sold", "Production costs")),
    Account("IS.GP", "Gross profit", "IS", "subtotal", train=(
        "Gross profit", "Gross margin", "Gross income"),
        heldout=("Gross profit on sales", "Total gross profit")),
    Account("IS.SGA", "Selling, general & administrative", "IS", "expense", train=(
        "Selling, general and administrative expenses", "SG&A", "Operating expenses",
        "General and administrative expenses", "Selling and administrative expenses",
        "Overheads"),
        heldout=("Distribution and administrative costs", "Selling & admin expenses",
                 "Admin and selling costs", "Other operating expenses",
                 "Sales, general & admin")),
    Account("IS.DA", "Depreciation & amortization", "IS", "expense", train=(
        "Depreciation and amortization", "Depreciation", "D&A",
        "Depreciation & amortisation", "Amortization and depreciation"),
        heldout=("Depreciation expense", "Depreciation of property and equipment",
                 "Amortisation and depreciation charges")),
    Account("IS.EBIT", "Operating income (EBIT)", "IS", "subtotal", train=(
        "Operating income", "Operating profit", "EBIT", "Income from operations",
        "Profit from operations"),
        heldout=("Operating result", "Earnings before interest and taxes",
                 "Total operating income")),
    Account("IS.INT", "Interest expense", "IS", "expense", train=(
        "Interest expense", "Finance costs", "Interest paid", "Net interest expense",
        "Finance expense"),
        heldout=("Interest on borrowings", "Financing costs", "Interest and finance charges",
                 "Interest cost")),
    Account("IS.EBT", "Profit before tax", "IS", "subtotal", train=(
        "Income before income taxes", "Profit before tax", "Pre-tax income",
        "Earnings before tax", "EBT", "Income before tax"),
        heldout=("Profit before income tax", "Pretax profit", "Income before taxes",
                 "Earnings before income taxes")),
    Account("IS.TAX", "Income tax expense", "IS", "expense", train=(
        "Income tax expense", "Income taxes", "Tax expense", "Provision for income taxes",
        "Taxation"),
        heldout=("Income tax", "Tax charge", "Provision for taxes", "Corporate tax")),
    Account("IS.NI", "Net income", "IS", "subtotal", train=(
        "Net income", "Net profit", "Profit for the year", "Net earnings",
        "Profit after tax"),
        heldout=("Net profit for the period", "Net income attributable to owners",
                 "Profit for the period", "Earnings for the year")),
    # ---------------- balance sheet: assets ----------------
    Account("BS.CASH", "Cash & equivalents", "BS", "asset", "current", train=(
        "Cash and cash equivalents", "Cash", "Cash and equivalents", "Cash at bank",
        "Cash and bank balances"),
        heldout=("Cash on hand and in banks", "Cash & short-term deposits",
                 "Bank and cash")),
    Account("BS.AR", "Accounts receivable", "BS", "asset", "current", train=(
        "Accounts receivable", "Trade receivables", "Receivables", "Debtors",
        "Trade and other receivables", "Accounts receivable, net"),
        heldout=("Trade debtors", "Receivables from customers", "Customer receivables, net",
                 "Trade accounts receivable")),
    Account("BS.INV", "Inventory", "BS", "asset", "current", train=(
        "Inventory", "Inventories", "Stock", "Merchandise inventory"),
        heldout=("Stock in trade", "Raw materials and finished goods",
                 "Inventories, net", "Goods held for resale")),
    Account("BS.OCA", "Other current assets", "BS", "asset", "current", train=(
        "Other current assets", "Prepaid expenses", "Prepayments",
        "Prepaid expenses and other current assets"),
        heldout=("Prepayments and other assets", "Deposits and prepayments",
                 "Other short-term assets")),
    Account("BS.TCA", "Total current assets", "BS", "subtotal", "current", train=(
        "Total current assets", "Current assets total"),
        heldout=("Total of current assets", "Aggregate current assets")),
    Account("BS.PPE", "Property, plant & equipment (net)", "BS", "asset", "noncurrent", train=(
        "Property, plant and equipment", "Property, plant and equipment, net", "PP&E",
        "Fixed assets", "Net fixed assets", "Tangible fixed assets"),
        heldout=("Plant and equipment, net", "Property and equipment, net of depreciation",
                 "Land, buildings and machinery", "Net PP&E")),
    Account("BS.ONCA", "Other non-current assets", "BS", "asset", "noncurrent", train=(
        "Other non-current assets", "Intangible assets", "Other long-term assets",
        "Goodwill and intangibles", "Other noncurrent assets"),
        heldout=("Long-term investments and other assets", "Non-current other assets",
                 "Intangibles and other assets")),
    Account("BS.TA", "Total assets", "BS", "subtotal", train=(
        "Total assets", "Assets total"),
        heldout=("Total assets employed", "Sum of assets")),
    # ---------------- balance sheet: liabilities ----------------
    Account("BS.AP", "Accounts payable", "BS", "liability", "current", train=(
        "Accounts payable", "Trade payables", "Creditors", "Trade and other payables",
        "Payables"),
        heldout=("Trade creditors", "Amounts owed to suppliers", "Supplier payables",
                 "Accounts payable and accruals")),
    Account("BS.STD", "Short-term debt & current LTD", "BS", "liability", "current", train=(
        "Short-term debt", "Current portion of long-term debt", "Short-term borrowings",
        "Current maturities of long-term debt", "Bank overdraft and short-term loans"),
        heldout=("Current portion of borrowings", "Loans due within one year",
                 "Notes payable, current", "Short-term loans")),
    Account("BS.ACCR", "Accrued & other current liabilities", "BS", "liability", "current", train=(
        "Accrued liabilities", "Accrued expenses", "Other current liabilities",
        "Accruals", "Accrued expenses and other liabilities"),
        heldout=("Accrued expenses payable", "Other short-term liabilities",
                 "Accruals and deferred income")),
    Account("BS.TCL", "Total current liabilities", "BS", "subtotal", "current", train=(
        "Total current liabilities", "Current liabilities total"),
        heldout=("Total of current liabilities", "Aggregate current liabilities")),
    Account("BS.LTD", "Long-term debt", "BS", "liability", "noncurrent", train=(
        "Long-term debt", "Long-term borrowings", "Term loan", "Bank loans",
        "Long-term debt, net of current portion", "Non-current borrowings"),
        heldout=("Borrowings due after one year", "Term loans, non-current",
                 "Long-term notes payable", "Loans payable after twelve months")),
    Account("BS.ONCL", "Other non-current liabilities", "BS", "liability", "noncurrent", train=(
        "Other non-current liabilities", "Deferred tax liabilities", "Other long-term liabilities",
        "Provisions", "Other noncurrent liabilities"),
        heldout=("Deferred taxes and other liabilities", "Long-term provisions",
                 "Non-current other liabilities")),
    Account("BS.TL", "Total liabilities", "BS", "subtotal", train=(
        "Total liabilities", "Liabilities total"),
        heldout=("Total of liabilities", "Total debts and liabilities")),
    # ---------------- balance sheet: equity ----------------
    Account("BS.SC", "Share capital", "BS", "equity", train=(
        "Share capital", "Common stock", "Paid-in capital", "Issued capital",
        "Capital stock", "Common stock and additional paid-in capital"),
        heldout=("Ordinary shares", "Contributed capital", "Members' capital",
                 "Owners' capital contributions")),
    Account("BS.RE", "Retained earnings", "BS", "equity", train=(
        "Retained earnings", "Accumulated profits", "Retained profits",
        "Accumulated earnings", "Retained earnings (deficit)"),
        heldout=("Accumulated surplus", "Undistributed profits", "Reserves and retained earnings",
                 "Profit and loss reserve")),
    Account("BS.TE", "Total equity", "BS", "subtotal", train=(
        "Total equity", "Total shareholders' equity", "Total stockholders' equity",
        "Shareholders' equity", "Net worth"),
        heldout=("Total owners' equity", "Equity attributable to owners",
                 "Total members' equity")),
    Account("BS.TLE", "Total liabilities & equity", "BS", "subtotal", train=(
        "Total liabilities and equity", "Total liabilities and shareholders' equity",
        "Total equity and liabilities", "Total liabilities and stockholders' equity"),
        heldout=("Total liabilities & owners' equity", "Total funding",
                 "Liabilities and equity, total")),
]

BY_CODE: dict[str, Account] = {a.code: a for a in ACCOUNTS}
IS_CODES = [a.code for a in ACCOUNTS if a.statement == "IS"]
BS_CODES = [a.code for a in ACCOUNTS if a.statement == "BS"]
EXPENSE_CODES = {a.code for a in ACCOUNTS if a.kind == "expense"}

# Subtotal definitions: code -> list of (component code, sign)
SUBTOTALS: dict[str, list[tuple[str, int]]] = {
    "IS.GP": [("IS.REV", 1), ("IS.COGS", -1)],
    "IS.EBIT": [("IS.GP", 1), ("IS.SGA", -1), ("IS.DA", -1)],
    "IS.EBT": [("IS.EBIT", 1), ("IS.INT", -1)],
    "IS.NI": [("IS.EBT", 1), ("IS.TAX", -1)],
    "BS.TCA": [("BS.CASH", 1), ("BS.AR", 1), ("BS.INV", 1), ("BS.OCA", 1)],
    "BS.TA": [("BS.TCA", 1), ("BS.PPE", 1), ("BS.ONCA", 1)],
    "BS.TCL": [("BS.AP", 1), ("BS.STD", 1), ("BS.ACCR", 1)],
    "BS.TL": [("BS.TCL", 1), ("BS.LTD", 1), ("BS.ONCL", 1)],
    "BS.TE": [("BS.SC", 1), ("BS.RE", 1)],
    "BS.TLE": [("BS.TL", 1), ("BS.TE", 1)],
}
