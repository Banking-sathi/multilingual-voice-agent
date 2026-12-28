# Savings accounts and term deposits (CASA + TD)

> **SIMULATED BANK. Condensed from the "CASA + TD" knowledge base that AU Small Finance Bank provided for the AUreka hackathon.** Interest rates and the charges in the bank's rate sheet are in Rates at a Glance (effective 23 April 2026).

## Choosing a savings account

Savings accounts covered by the document. FD is a fixed deposit.

| Account | For | Minimum balance |
| --- | --- | --- |
| Royale | Premium affluent | ₹1 lakh average monthly balance or ₹20 lakh FD |
| Royale for Company Secretaries | ICSI members | Nil |
| Platinum | Affluent | ₹25,000 average monthly balance |
| Value | Mass market | ₹10,000 average monthly balance urban, ₹5,000 core; or FD ₹1 lakh urban, ₹50,000 core |
| Digital | Online opening | Zero |
| Swadesh | New customers, cashback | ₹5,000 average monthly balance on the rate sheet; the document also gives ₹10,000 average quarterly balance or ₹1 lakh FD |
| Vikaas | Income below ₹5 lakh a year | ₹1,000 average monthly balance, zero on conditions |
| Kisan | Farmers with an AU loan | ₹2,000 average quarterly balance or ₹25,000 FD |
| Kids | Children below 18 | No non-maintenance charge |
| BSBDA | Basic banking | Nil |
| Senior Citizen | Age 60 or older | ₹10,000 average monthly balance urban, ₹5,000 core; or FD ₹1 lakh urban, ₹50,000 core |
| Women | Existing holders only | ₹10,000 average monthly balance urban, ₹5,000 core; or FD ₹1 lakh urban, ₹50,000 core |
| Aarambh | AU home or vehicle loan customers | Nil |
| Institution | NGOs, trusts, societies | Nil |
| NRI (NRE, NRO) | NRIs, PIOs, OCIs | See Rates at a Glance |
| Platinum World | Premium NRIs | ₹1 lakh average monthly balance |

The bank also has Ivy, Eternity, Student, AU Lite and Government Banking savings accounts, Royale World for NRIs, and NRE and NRO current accounts. This document does not describe them, except Royale World, in two tables (see AU Royale World). Their minimum balance is on the rate sheet (`get_rate`).

Interest is paid monthly on each account in the table (not stated for Platinum). Instant online opening: Digital only. Opening with Video KYC: Digital, Value, Platinum, Royale, Kisan, Swadesh and BSBDA. Rates: see Rates at a Glance. Customer care: 1800-1200-1200.

## Which savings account gives what

For a caller who asks which account has a benefit: name every account on the line.

- Zero balance: Digital; BSBDA; Aarambh, for AU home or vehicle loan customers; Royale for Company Secretaries, for ICSI members; Institution, for NGOs and trusts; Vikaas, on conditions. On the rate sheet also Kids, Student, AU Lite and Government Banking.
- Free airport lounge visits: Royale and Royale for Company Secretaries, 8 domestic a year each, after ₹5,000 debit card spend in the previous calendar quarter; Platinum World, 4 domestic and 4 international a year; Swadesh, select domestic lounges; Royale World, for NRIs, no number given. For Platinum the document says "limited" or "not highlighted": do not promise any. Digital, Value, Vikaas and Kisan have none.
- Lockers: small, medium, file, large and extra large. The yearly rent goes by the size and by where the branch is; look it up on the rate sheet (`get_rate`). Locker rent is 50% off with Royale, Royale for Company Secretaries and Senior Citizen; 25% off with Platinum; special pricing with Platinum World. Standard rent with Value and Kisan; no discount with Digital.
- Cashback: Swadesh 5%, maximum ₹1,000 a month; Kisan 2%, maximum ₹500 a month. Digital, Value, Vikaas, BSBDA, Platinum and Royale have none.
- Relationship Manager: Royale, Institution, NRI accounts and Royale World. Platinum World has "relationship banking". Digital, Value, Platinum, Kisan, Vikaas, Swadesh, Kids, BSBDA and Women have none.
- Family members: Royale up to 6 with the primary holder; Royale for Company Secretaries, add up to 5; Platinum up to 4 (one table says 3); Platinum World, add up to 3 family accounts; Royale World, no number given. Digital, Value, Kisan, Vikaas, Swadesh, BSBDA and Women have no family banking.
- Debit cards: the yearly fees are on the rate sheet (`get_rate`). Free debit card: BSBDA, Aarambh, Royale for Company Secretaries, Ivy and Eternity. For Value the document says complimentary but the rate sheet has a yearly fee: give the fee. For Royale the rate sheet says both free and a fee.
- Movie tickets (BookMyShow offer): Royale and Royale for Company Secretaries; "limited" on Platinum.
- Doorstep banking: Senior Citizen, Royale, Digital and Value; one table says "limited" for Value and Platinum. Video Banking for service requests: Value, Vikaas, Kids, BSBDA, Senior Citizen and NRI.
- Insurance with the debit card: Royale, Royale for Company Secretaries, Value, Digital, Vikaas, Kids, Aarambh, NRI and Platinum World. Only Digital and Vikaas have amounts in the document.
- Sending money (NEFT, RTGS, IMPS, UPI): in the AU 0101 app or NetBanking. For the charges, call `get_rate`. No limit per transfer is given, so do not offer one.
- Interest: the same on all of them, for senior citizens, and on NRE and NRO savings; the rate depends on the balance, not on the account.

## AU Royale Savings Account

Premium account for Indian citizens who keep average monthly balance of ₹1 lakh at family/group level, or an FD of ₹20 lakh at group level with tenure of at least 6 months.

- Non-maintenance charge: nil in the opening month and next 3 months, then 6% of the average monthly balance shortfall, maximum ₹600 a month.
- Family: add up to 5 members (6 with the primary holder); they share the Royale privileges.
- Airport lounge: 8 free domestic visits a year on the Royale Debit Card, after ₹5,000 card spend in the previous calendar quarter.
- Zero forex markup and zero charges on international money transfers; one table says remittance charges are "Standard" (the document gives both).
- Debit card: 2.5% markup on international merchant spends, fuel surcharge waiver, insurance, international ATM withdrawal.
- Locker: 50% off rent, 1 locker per family group, subject to Royale eligibility and availability.
- Dedicated Relationship Manager. 1-working-day service response guarantee. Special pricing on loans, subject to approval. Zero annual maintenance charges on Demat account.
- Documents: application form, recent passport-size photo, PAN, Aadhaar/Voter ID/Passport and address proof.

## AU Royale Savings Account for Company Secretaries

Zero-balance Royale program for residents of India who are active ICSI members.

- Not for customers in the AU Royale Chartered Accountant Program or AU M Circle Program: only 1 exclusive AU program at a time.
- No minimum balance, also for grouped family members (up to 5).
- Free AU Royale Debit Card with CS logo.
- Airport lounge: 8 free domestic visits a year, maximum 2 a quarter, after ₹5,000 or more debit card spend in the previous calendar quarter.
- BookMyShow: buy 1 get 1 free movie tickets, up to ₹250 off per ticket, twice a month.
- Zomato: 10% off, maximum ₹100, minimum order ₹399, once a month.
- BigBasket: 10% off, maximum ₹200, minimum order ₹999, once a month.
- 50% off locker rent (1 locker per group). Zero AMC on Demat account. Preferential forex rates. Instant personal loan without physical documents.
- ICSI membership number as account number, on request.
- Apply by Video Banking, at a branch or through customer care. Existing AU savings customers who are verified ICSI members can upgrade. Existing Royale customers can ask for the CS debit card once their membership is verified.

## AU Platinum Savings Account

For affluent resident customers; the document describes it only in comparison tables.

- Average monthly balance ₹25,000; a minimum balance penalty applies.
- Platinum Debit Card; its fee is on the rate sheet (`get_rate`).
- Family banking up to 4 members; one table says up to 3 (the document gives both).
- 25% locker discount. Relationship banking "limited", no Relationship Manager. Lounge access: the tables say "limited", "not highlighted" and "not core benefit". Standard remittance charges; no tax advice.

## AU Value Savings Account

Mass-market account for Indian residents with valid KYC documents issued by the Government of India.

- Balance: urban branch average monthly balance ₹10,000 or FD ₹1 lakh; core branch average monthly balance ₹5,000 or FD ₹50,000. A minimum balance penalty applies.
- Visa Gold Debit Card (the document says complimentary; the rate sheet has a yearly fee, `get_rate`), with purchase protection, insurance cover and 100+ merchant offers.
- AU 0101 app and NetBanking. Access to lockers, Demat, mutual funds, insurance and loans.
- Branches open up to 5 PM at selected locations. Doorstep cash and cheque pick-up and delivery.
- Documents: any valid KYC document such as Aadhaar, Passport, Driving Licence, Voter ID or National Population Register letter.
- Apply by Video Banking (PAN and Aadhaar needed), at any branch or through customer care.

## AU Digital Savings Account

Zero-balance account with no minimum balance penalty, opened fully online, for Indian citizens aged 18 or more with valid KYC documents. Suits students, salaried people and first-time customers.

- Documents: only Aadhaar card and PAN card.
- To open: apply online, complete Video KYC (in eligible locations), verify Aadhaar by OTP.
- RuPay Platinum Debit Card included; fee as per schedule.
- Insurance: personal accident ₹2 lakh, air accident ₹5 lakh, purchase protection ₹20,000.
- AU 0101 app and NetBanking: balance, fund transfers, bill payments, debit card management, FD booking, mutual funds, UPI. Doorstep cash and cheque pick-up and delivery.

## AU Swadesh Savings Account

Cashback account for Indian citizens aged 18 or older with no existing AU Bank relationship, in select AU branches only.

- Balance: ₹5,000 average monthly balance, on the rate sheet and in the document's fees table. The document's balance section says ₹10,000 average quarterly balance or FD ₹1 lakh. If asked, give both.
- Cashback: 5% on debit card spends and on recharges and bill payments in the AU 0101 app, maximum ₹1,000 a month; fuel spends count up to ₹10,000 a month. Product eligibility must be maintained.
- AU RuPay Platinum Debit Card: annual fee ₹200; up to ₹2 lakh a day in cash with the card.
- Free access to select domestic airport lounges.
- Cash deposit limit ₹3.5 lakh; cash withdrawal unlimited.
- Apply with personal and professional details, then Video KYC.

## AU Vikaas Savings Account

For Indian residents aged 18 or older with valid KYC documents and annual income below ₹5 lakh, offered to select customers at AU Bank's discretion.

- Balance: average monthly balance ₹1,000. Zero balance is allowed with monthly credits of at least ₹5,000 or an active PMJJBY, PMSBY or APY scheme.
- Non-maintenance charge: 6% of the average monthly balance shortfall, maximum ₹50; none if the zero-balance condition is met.
- AU RuPay Classic Debit Card, annual fee ₹200.
- Up to 5 free ATM withdrawals at AU and other bank ATMs. Recurring deposit facility.
- Cash deposit: free up to 5 transactions or ₹50,000 a month, whichever comes first; then ₹5 per ₹1,000, minimum ₹100.
- Online RTGS, NEFT, UPI and intra-bank transfers: unlimited. IMPS online: ₹2.50 up to ₹10,000; ₹5 for ₹10,001 to ₹1 lakh; ₹15 above ₹1 lakh.
- At a branch: RTGS ₹10 per transaction; NEFT ₹2 up to ₹1 lakh, ₹10 above ₹1 lakh.
- Maximum monthly credit: AU Bank's document gives two figures, ₹1 lakh in the product features and ₹5 lakh in the FAQ. Say both.
- Insurance: card liability ₹75,000, purchase protection ₹20,000, personal accident ₹1 lakh, air personal accident ₹1 lakh.
- Apply at any AU branch with KYC documents and photographs.

## AU Kisan Savings Account

Who can open it: farmers who are Indian citizens, aged 18 or older, with an active loan from AU Bank.

- Balance: average quarterly balance ₹2,000 or FD ₹25,000. Non-maintenance charges are waived with an active AU farm loan.
- AU RuPay Classic Debit Card. The rate sheet has two yearly fees that fit: a lower one for a Kisan account, and the card's own, which this document gives too. Look up "RuPay Classic debit card" (`get_rate`) and say both.
- Cashback: 2% on debit card transactions and on recharges and bill payments in the AU 0101 app, maximum ₹500 a month. Fuel benefit up to ₹10,000 monthly spend.
- Cash deposit limit ₹2 lakh; cash withdrawal unlimited.
- Documents: application form, passport-size photos, loan sanction document, identity proof, address proof.
- Apply with personal and professional details, then Video KYC. Only through select AU branches.

## AU Kids Savings Account

For children below 18 who are residents of India with government-issued KYC documents; managed by a parent or legal guardian.

- No non-maintenance charges. VISA Gold Debit Card for children above 10 years (one table says 10 and above); parents can set transaction limits.
- Tax: interest is generally clubbed with the parent's or guardian's income. Up to ₹1,500 per minor child may be exempt under Section 10(32) of the Income Tax Act, subject to conditions.
- The debit card includes card liability insurance, purchase protection and personal accident cover. Cash can be deposited without a deposit slip. AU 0101 app, NetBanking and Phone Banking.
- Apply on the AU Bank website or at a branch.

## AU BSBDA Savings Account

BSBDA is the Basic Savings Bank Deposit Account, introduced by the RBI for financial inclusion, with no average monthly balance requirement and no non-maintenance charges.

- Eligibility: citizen of India, no BSBDA with any bank including AU, individual capacity only (not as Karta of an HUF).
- For first-time customers and people from economically weaker sections. Only 1 BSBDA per person. AU Bank states BSBDA holders can open another savings account in the same bank.
- Free RuPay Classic Debit Card, passbook and e-statements.
- Apply with personal and professional details, then Video KYC.

## AU Senior Citizen Savings Account

For Indian residents aged 60 or older.

- Balance: urban branch average monthly balance ₹10,000 or FD ₹1 lakh; core branch average monthly balance ₹5,000 or FD ₹50,000.
- Extra 0.50% a year interest on AU fixed deposits.
- Doorstep banking, Video Banking, Senior Citizen service desks at branches.
- 50% off locker rent. AU Gold Debit Card.
- Higher cash deposit limits and additional insurance benefits; the document gives no figures.
- Free Swiggy One BLCK membership. Additional 10% discount on services through NoBroker.
- MediBuddy membership: none given any more, since 1 July 2026. Asked whether the account comes with it, the answer is no. The document does not say what happens to a membership given before.

## AU Women Savings Account

New customer onboarding is discontinued; existing holders continue under the Schedule of Charges.

- It was for Indian women citizens aged 18 or above.
- Balance: urban branch average monthly balance ₹10,000 or FD ₹1 lakh; core branch average monthly balance ₹5,000 or FD ₹50,000.
- Visa Gold Debit Card, daily transaction limit ₹75,000.

## AU Aarambh Savings Account

Zero-balance account for Indian citizens with an active AU Home Loan or Vehicle Loan and no other AU savings account; individual capacity only (not as Karta of an HUF).

- Free RuPay Classic Debit Card with insurance.
- Free monthly e-statements, online utility bill payments, duplicate statements and stop cheque requests.
- Apply through AU Bank channels, subject to account opening requirements.
- NEFT, RTGS, IMPS and demand drafts; cash deposit machines; SMS and email alerts for transactions.

## AU Institution Savings Account

For NGOs, trusts, societies, associations, clubs, charitable hospitals, registered and unregistered SHGs, DWCRA groups, primary cooperative credit societies, Village Industries and Khadi Boards, Agricultural Produce Market Committees, government bodies and scheme agencies, and eligible companies, as per RBI guidelines; no minimum balance requirement.

- Dedicated Relationship Manager and cash management solutions.
- Free cash deposits and free cheque collection across branches.
- Apply on the AU Bank website, at a branch or through customer care.
- Documents: account opening form, Trust Deed or Bye-laws, Registration Certificate (if registered), Board Resolution, Income Tax exemption certificate if applicable, Officially Valid Documents of authorised signatories.

## AU NRI Savings Account

NRE and NRO savings accounts for NRIs, PIOs and OCIs; NRIs cannot hold regular savings accounts.

- NRE: foreign currency deposits only, so Indian rupees cannot be deposited in it. Freely repatriable, interest tax free.
- NRO: Indian and foreign currency deposits, repatriation up to USD 1 million a year, interest taxable in India.
- Both: withdrawal in INR. Up to USD 1 million a calendar year can move from NRO to NRE, subject to regulations.
- NRIs: Indian citizens abroad for employment, studies, business or vocation; Government, UN or PSU employees deputed overseas; mariners, oil rig workers, foreign-registered airline staff.
- PIOs and OCIs: foreign passport holder with Indian lineage; parent or grandparent was an Indian citizen; spouse of an Indian citizen or PIO.
- Zero forex markup and zero charges on inward and outward remittances. The document says digital RTGS, NEFT and IMPS are free and unlimited; the rate sheet lists transfer charges and names no exception for NRI accounts.
- Dedicated Relationship Manager. Free Indian tax advisory: nritaxadvisory@aubank.in.
- Hotel and flight bookings in the AU 0101 app. A PO Box facility to send account documents. Also lockers, insurance, loans and investments.
- Visa Platinum NRE Debit Card. A family member in India can manage the account as mandate holder.
- Documents: application form, photos, Indian or foreign passport, valid visa, work permit or residence permit, OCI card or PIO declaration, Indian and overseas address proof, FATCA/CRS declaration.
- Apply at a branch; call +91-1417141000, +91-1416673220 or missed call +91-9699099408; or email nriservices@aubank.in for overseas document pickup.

## AU Platinum World Program

Premium NRI program on NRE and NRO savings accounts, with average monthly balance of ₹1 lakh or a combined NRE + NRO balance of ₹1 lakh.

- Eligibility and documents: as for the AU NRI Savings Account, except UN employees are not listed and the spouse of an OCI is.
- Welcome vouchers worth up to ₹1,500.
- Zero forex markup and zero charges on inward and outward remittances.
- Airport lounge: 4 free domestic and 4 free international visits a year.
- Family: add up to 3 family accounts; a comparison table says up to 4 members (the document gives both).
- Free tax advice from the NRI tax desk. AU Platinum Debit Card.
- Special pricing on lockers. Access to investment products, protection solutions and financial planning help.
- Apply at a branch, call 0141-7141000 (international call charges may apply) or email nriservices@aubank.in for overseas document pickup.

## AU Royale World

For high-net-worth NRIs. It is not Platinum World, and not Royale, which is for residents. The document has it only in two comparison tables.

- Balance: a higher tier than Platinum World; look it up on the rate sheet (`get_rate`).
- Zero remittance charges and tax advice.
- A premium Relationship Manager and family banking (no number of members given).
- Airport lounge: "premium global" benefits, no number given.

## Fixed deposits

A fixed deposit (FD) runs from 7 days to 10 years, with a minimum deposit of ₹1,000. It suits people who want guaranteed returns and safe capital. To a caller who wants to know more, offer the rates, the overdraft against an FD or the green FD.

- Rates: see Rates at a Glance. Senior citizens (60 years and above): extra 0.50% a year on AU fixed deposits; the senior rate is quoted for eligible deposits below ₹3 crore. NRE, NRO and FCNR (B) deposits have their own rates there, with no senior rate; NRE deposits start at 12 months.
- Interest is paid monthly, quarterly or at maturity. The bank can change its rates at its own discretion.
- Fixed Deposit Overdraft Account: funds against an FD without closing it; interest only on the amount used; flexible repayment; minimum FD ₹1,000. For people who need money without breaking their FD.
- AU Planet First Green Fixed Deposit (the green FD): supports environmentally sustainable sectors; minimum ₹5,000; for people who want returns and also want to support sustainability. It has its own interest rate, with no rate by tenure: do not ask for one. When you describe it, look the rate up (`get_rate`, "Planet First") and say it.
- COVID Shield Deposit: for emergencies; high returns with additional benefits and protection features; minimum ₹1,000. The document does not name the benefits, the rate or the tenure: the deposits team can confirm them.
- Before opening a deposit the bank suggests checking the interest rate, the tenure, the premature withdrawal penalty, how often interest is paid, the auto-renewal conditions and the minimum deposit.
- AU FCNR (B) Deposit for NRIs: only in USD, EUR, GBP or CAD, no other currency; renewal facility; minimum 500 units of the currency. For NRIs who want to keep foreign currency without exchange-rate risk.

## Recurring deposits

A recurring deposit (RD) is a regular monthly saving with a minimum instalment of ₹100 a month. It suits salaried people and anyone building a savings habit.

- Senior citizens (60 years and above) get 0.50% additional interest.
- The provided documents give no recurring deposit rate; the deposits team can confirm it.

## Current accounts

Current accounts are for businesses, professionals, institutions and corporates; they generally earn no interest. NRE and NRO current accounts are on the rate sheet, for their minimum balance.

- Who can open one: proprietorships, partnerships, companies, startups, MSMEs, organisations and entrepreneurs.
- Unlimited business transactions; cheques and demand drafts; NEFT, RTGS and IMPS; UPI, QR and POS collections; cash management; credit facilities.

- Balance: AU Current Account Basic ₹10,000 average monthly balance; Platinum Business ₹1 lakh average monthly balance; Royale Business Program ₹5 lakh group average monthly balance; AU Power Account zero balance with at least 1 transaction of ₹100 a month through QR or POS.
- Royale Business Program: own choice of account number, grouped business and family accounts, Relationship Manager.
- For a Chartered Accountant or a Company Secretary: Royale Business for Chartered Accountants, or for Company Secretaries. No minimum balance; membership number as account number. Discounts on ERP and accounting tools for Chartered Accountants, and on compliance and governance tools for Company Secretaries.
- For a doctor or a clinic: Royale Business Doctors. For an agri business: Royale Business Agri. Each has higher cash deposit limits, free QR and Soundbox, and preferential loan pricing.
- For a pharma business: Royale Business Pharma, with a higher cash deposit limit, preferential loan pricing and an overdraft facility.
- Institution Current Account: preferential pricing on Letters of Credit and Bank Guarantees; average quarterly balance flexibility of ₹5 lakh.
- Free debit card on all packages. In the AU 0101 Business App: apply for and manage a current account, get a QR and Soundbox, ask for cheque books. Depending on the account: a Relationship Manager, doorstep banking and 24x7 support.
- Documents: account opening form, PAN of business or proprietor, KYC documents, business address proof, Beneficial Ownership and FATCA declarations, authorised signatory KYC, initial funding cheque as per package.
