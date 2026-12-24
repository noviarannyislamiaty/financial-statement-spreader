"""A second held-out label set, written AFTER the rules were frozen.

The first held-out list (coa.Account.heldout) was visible while the keyword
rules were written, so its accuracy is optimistic. This list was written
afterwards and the rules were not changed to fit it. It is the honest number.
"""

BLIND_CASES: list[tuple[str, str, str, str]] = [
    ("Sales to third parties", "IS", "", "IS.REV"),
    ("Fee income", "IS", "", "IS.REV"),
    ("Net revenues from services", "IS", "", "IS.REV"),
    ("Cost of services rendered", "IS", "", "IS.COGS"),
    ("Materials and labour consumed", "IS", "", "IS.COGS"),
    ("Gross result", "IS", "", "IS.GP"),
    ("Staff and office costs", "IS", "", "IS.SGA"),
    ("Marketing, general and administration", "IS", "", "IS.SGA"),
    ("Amortization of intangibles and depreciation", "IS", "", "IS.DA"),
    ("Operating earnings", "IS", "", "IS.EBIT"),
    ("Interest charges on loans", "IS", "", "IS.INT"),
    ("Net finance costs", "IS", "", "IS.INT"),
    ("Result before taxation", "IS", "", "IS.EBT"),
    ("Income tax provision", "IS", "", "IS.TAX"),
    ("Net income for the year", "IS", "", "IS.NI"),
    ("Profit attributable to shareholders", "IS", "", "IS.NI"),
    ("Cash in hand", "BS", "current", "BS.CASH"),
    ("Short-term bank deposits and cash", "BS", "current", "BS.CASH"),
    ("Amounts due from customers", "BS", "current", "BS.AR"),
    ("Finished goods and work in progress", "BS", "current", "BS.INV"),
    ("Prepaid rent and other assets", "BS", "current", "BS.OCA"),
    ("Total current assets, net", "BS", "current", "BS.TCA"),
    ("Buildings and equipment, net", "BS", "noncurrent", "BS.PPE"),
    ("Software and other intangibles", "BS", "noncurrent", "BS.ONCA"),
    ("Grand total of assets", "BS", "", "BS.TA"),
    ("Due to suppliers", "BS", "current", "BS.AP"),
    ("Revolving credit facility, current", "BS", "current", "BS.STD"),
    ("Wages and taxes accrued", "BS", "current", "BS.ACCR"),
    ("Total short-term liabilities", "BS", "current", "BS.TCL"),
    ("Senior secured term loan", "BS", "noncurrent", "BS.LTD"),
    ("Lease and other long-term obligations", "BS", "noncurrent", "BS.ONCL"),
    ("Total liabilities, all", "BS", "", "BS.TL"),
    ("Issued share capital", "BS", "equity", "BS.SC"),
    ("Accumulated deficit", "BS", "equity", "BS.RE"),
    ("Total equity of owners", "BS", "equity", "BS.TE"),
    ("TOTAL LIABILITIES AND OWNERS' EQUITY", "BS", "", "BS.TLE"),
]
