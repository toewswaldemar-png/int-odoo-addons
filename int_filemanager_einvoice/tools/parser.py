"""Read an electronic invoice (XRechnung, ZUGFeRD or Factur-X data) into plain values.

Two syntaxes carry the European standard EN 16931: UBL (``Invoice`` and ``CreditNote``) and UN/CEFACT CII
(``CrossIndustryInvoice``). A file in neither is no e-invoice (``NotEInvoice``); a file in one of them
that lacks what every invoice has is a faulty one (``InvalidEInvoice``). The module knows nothing of Odoo,
so the tests run without a database.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from lxml import etree

MAX_SIZE = 20 * 1024 * 1024

NS = {
    "inv": "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "crn": "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}
# The types of document (UNTDID 1001) that are credit notes.
CREDIT_NOTE_CODES = {"81", "83", "381", "396"}


class EInvoiceError(Exception):
    """The base of the two ways a file can fail."""


class NotEInvoice(EInvoiceError):
    """The file is no invoice in a known syntax (it may be any other XML file)."""


class InvalidEInvoice(EInvoiceError):
    """The file is an invoice in a known syntax but lacks something every invoice has."""


@dataclass
class Party:
    name: str = ""
    vat: str = ""
    street: str = ""
    zip: str = ""
    city: str = ""
    country: str = ""
    email: str = ""
    contact_name: str = ""
    contact_phone: str = ""
    contact_email: str = ""


@dataclass
class Line:
    number: str = ""
    name: str = ""
    description: str = ""
    seller_code: str = ""
    quantity: Decimal = Decimal(0)
    unit: str = ""
    unit_price: Decimal = Decimal(0)
    discount: Decimal = Decimal(0)
    discount_percent: Decimal | None = None
    discount_reason: str = ""
    tax_rate: Decimal | None = None
    tax_category: str = ""
    net: Decimal = Decimal(0)


@dataclass
class TaxPart:
    rate: Decimal | None
    base: Decimal
    tax: Decimal
    category: str = ""


@dataclass
class EInvoice:
    syntax: str = ""  # "ubl" or "cii"
    kind: str = "invoice"  # "invoice" or "credit_note"
    customization: str = ""
    number: str = ""
    issue_date: date | None = None
    due_date: date | None = None
    delivery_date: date | None = None
    currency: str = ""
    buyer_reference: str = ""
    seller: Party = field(default_factory=Party)
    buyer: Party = field(default_factory=Party)
    iban: str = ""
    bic: str = ""
    payment_reference: str = ""
    account_holder: str = ""
    delivery: Party = field(default_factory=Party)
    object_reference: str = ""
    payment_terms: str = ""
    notes: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    tax_parts: list = field(default_factory=list)
    net: Decimal = Decimal(0)
    tax: Decimal = Decimal(0)
    gross: Decimal = Decimal(0)
    prepaid: Decimal = Decimal(0)
    payable: Decimal = Decimal(0)


def parse(data):
    """Return the ``EInvoice`` in ``data`` (bytes).

    :raises NotEInvoice: the file is no e-invoice
    :raises InvalidEInvoice: the file is one, but faulty
    """
    if len(data) > MAX_SIZE:
        message = "The file is too big for an invoice."
        raise NotEInvoice(message)
    if re.search(rb"<!DOCTYPE|<!ENTITY", data[:4096], re.IGNORECASE):
        # A DTD has no place in an invoice, and entities are how attacks on XML readers work.
        message = "The file has a document type declaration."
        raise NotEInvoice(message)
    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        dtd_validation=False,
        huge_tree=False,
    )
    try:
        root = etree.fromstring(data, parser)  # noqa: S320 (entities, network and DTD are off)
    except etree.XMLSyntaxError as error:
        raise NotEInvoice(f"The file is no XML: {error}") from error
    tag = etree.QName(root)
    if tag.namespace == NS["inv"] and tag.localname == "Invoice":
        invoice = _parse_ubl(root, credit=False)
    elif tag.namespace == NS["crn"] and tag.localname == "CreditNote":
        invoice = _parse_ubl(root, credit=True)
    elif tag.namespace == NS["rsm"] and tag.localname == "CrossIndustryInvoice":
        invoice = _parse_cii(root)
    else:
        message = "The file is no invoice in UBL or CII."
        raise NotEInvoice(message)
    _check(invoice)
    return invoice


def _check(invoice):
    missing = [
        label
        for label, value in (
            ("invoice number", invoice.number),
            ("issue date", invoice.issue_date),
            ("seller name", invoice.seller.name),
            ("currency", invoice.currency),
        )
        if not value
    ]
    if missing:
        raise InvalidEInvoice("The invoice lacks: " + ", ".join(missing) + ".")


def _text(node, path):
    """Return the text of the first element or attribute at ``path`` below ``node``, white space made single."""
    if node is None:
        return ""
    found = node.xpath(path, namespaces=NS)
    if not found:
        return ""
    value = found[0]
    text = value if isinstance(value, str) else (value.text or "")
    return " ".join(text.split())


def _first(node, path):
    if node is None:
        return None
    found = node.xpath(path, namespaces=NS)
    return found[0] if found else None


def _decimal(value, default=Decimal(0)):
    try:
        return Decimal(value.strip())
    except (InvalidOperation, AttributeError):
        return default


def _optional_decimal(value):
    try:
        return Decimal(value.strip())
    except (InvalidOperation, AttributeError):
        return None


def _ubl_date(value):
    try:
        return date.fromisoformat(value[:10]) if value else None
    except ValueError:
        return None


def _cii_date(value):
    """Return the date of a CII date string: format 102 is ``YYYYMMDD``, an ISO date is accepted as well."""
    value = (value or "").strip()
    for length, pattern in ((8, "%Y%m%d"), (10, "%Y-%m-%d")):
        try:
            return datetime.strptime(value[:length], pattern).date()
        except ValueError:
            continue
    return None


def _notes(node, path):
    return [
        " ".join((note.text or "").split())
        for note in node.xpath(path, namespaces=NS)
        if (note.text or "").strip()
    ]


def _sum(values):
    return sum(values, Decimal(0))


def _parse_ubl(root, credit):
    invoice = EInvoice(syntax="ubl")
    type_code = _text(
        root,
        "cbc:CreditNoteTypeCode" if credit else "cbc:InvoiceTypeCode",
    )
    invoice.kind = (
        "credit_note" if credit or type_code in CREDIT_NOTE_CODES else "invoice"
    )
    invoice.customization = _text(root, "cbc:CustomizationID")
    invoice.number = _text(root, "cbc:ID")
    invoice.issue_date = _ubl_date(_text(root, "cbc:IssueDate"))
    invoice.due_date = _ubl_date(
        _text(root, "cbc:DueDate")
        or _text(root, "cac:PaymentMeans/cbc:PaymentDueDate"),
    )
    invoice.delivery_date = _ubl_date(
        _text(root, "cac:Delivery/cbc:ActualDeliveryDate"),
    )
    invoice.currency = _text(root, "cbc:DocumentCurrencyCode")
    invoice.buyer_reference = _text(root, "cbc:BuyerReference")
    invoice.notes = _notes(root, "cbc:Note")
    invoice.seller = _ubl_party(_first(root, "cac:AccountingSupplierParty/cac:Party"))
    invoice.buyer = _ubl_party(_first(root, "cac:AccountingCustomerParty/cac:Party"))
    means = _first(root, "cac:PaymentMeans")
    invoice.iban = _text(means, "cac:PayeeFinancialAccount/cbc:ID")
    invoice.bic = _text(
        means,
        "cac:PayeeFinancialAccount/cac:FinancialInstitutionBranch/cbc:ID",
    )
    invoice.payment_reference = _text(means, "cbc:PaymentID")
    invoice.account_holder = _text(means, "cac:PayeeFinancialAccount/cbc:Name")
    delivery = _first(root, "cac:Delivery")
    invoice.delivery = _ubl_address(
        _first(delivery, "cac:DeliveryLocation/cac:Address"),
    )
    invoice.delivery.name = _text(delivery, "cac:DeliveryParty/cac:PartyName/cbc:Name")
    # 130: the identifier of the invoiced object (here: the vehicle).
    invoice.object_reference = _text(
        root,
        "cac:AdditionalDocumentReference[cbc:DocumentTypeCode='130']/cbc:ID",
    )
    invoice.payment_terms = _text(root, "cac:PaymentTerms/cbc:Note")
    for part in root.xpath("cac:TaxTotal/cac:TaxSubtotal", namespaces=NS):
        invoice.tax_parts.append(
            TaxPart(
                rate=_optional_decimal(_text(part, "cac:TaxCategory/cbc:Percent")),
                category=_text(part, "cac:TaxCategory/cbc:ID"),
                base=_decimal(_text(part, "cbc:TaxableAmount")),
                tax=_decimal(_text(part, "cbc:TaxAmount")),
            ),
        )
    total = _first(root, "cac:LegalMonetaryTotal")
    invoice.net = _decimal(
        _text(total, "cbc:TaxExclusiveAmount")
        or _text(total, "cbc:LineExtensionAmount"),
    )
    invoice.gross = _decimal(_text(total, "cbc:TaxInclusiveAmount"))
    invoice.prepaid = _decimal(_text(total, "cbc:PrepaidAmount"))
    # The tax of the invoice is the total in the currency of the invoice (a second total may be in the
    # currency of the tax); without one it is what the parts add up to.
    tax = ""
    for amount in root.xpath("cac:TaxTotal/cbc:TaxAmount", namespaces=NS):
        if amount.get("currencyID") == invoice.currency:
            tax = (amount.text or "").strip()
            break
    invoice.tax = _decimal(tax, _sum(part.tax for part in invoice.tax_parts))
    if not invoice.gross:
        invoice.gross = invoice.net + invoice.tax
    invoice.payable = _decimal(_text(total, "cbc:PayableAmount"), invoice.gross)
    line_tag = "cac:CreditNoteLine" if credit else "cac:InvoiceLine"
    quantity_tag = "cbc:CreditedQuantity" if credit else "cbc:InvoicedQuantity"
    for element in root.xpath(line_tag, namespaces=NS):
        quantity = _first(element, quantity_tag)
        allowance = "cac:AllowanceCharge[cbc:ChargeIndicator='false']"
        discounts = element.xpath(
            "cac:AllowanceCharge[cbc:ChargeIndicator='false']/cbc:Amount",
            namespaces=NS,
        )
        invoice.lines.append(
            Line(
                number=_text(element, "cbc:ID"),
                name=_text(element, "cac:Item/cbc:Name"),
                description=_text(element, "cac:Item/cbc:Description"),
                seller_code=_text(
                    element,
                    "cac:Item/cac:SellersItemIdentification/cbc:ID",
                ),
                quantity=_decimal(quantity.text if quantity is not None else ""),
                unit=quantity.get("unitCode", "") if quantity is not None else "",
                unit_price=_decimal(_text(element, "cac:Price/cbc:PriceAmount")),
                discount=_sum(_decimal(amount.text) for amount in discounts),
                discount_percent=_optional_decimal(
                    _text(element, f"{allowance}/cbc:MultiplierFactorNumeric"),
                ),
                discount_reason=_text(
                    element,
                    f"{allowance}/cbc:AllowanceChargeReason",
                ),
                tax_rate=_optional_decimal(
                    _text(element, "cac:Item/cac:ClassifiedTaxCategory/cbc:Percent"),
                ),
                tax_category=_text(
                    element,
                    "cac:Item/cac:ClassifiedTaxCategory/cbc:ID",
                ),
                net=_decimal(_text(element, "cbc:LineExtensionAmount")),
            ),
        )
    return invoice


def _ubl_party(party):
    if party is None:
        return Party()
    vat = ""
    for scheme in party.xpath("cac:PartyTaxScheme", namespaces=NS):
        if _text(scheme, "cac:TaxScheme/cbc:ID") in ("VAT", ""):
            vat = _text(scheme, "cbc:CompanyID")
            if vat:
                break
    return Party(
        name=_text(party, "cac:PartyLegalEntity/cbc:RegistrationName")
        or _text(party, "cac:PartyName/cbc:Name"),
        vat=vat,
        street=_text(party, "cac:PostalAddress/cbc:StreetName"),
        zip=_text(party, "cac:PostalAddress/cbc:PostalZone"),
        city=_text(party, "cac:PostalAddress/cbc:CityName"),
        country=_text(party, "cac:PostalAddress/cac:Country/cbc:IdentificationCode"),
        email=_text(party, "cac:Contact/cbc:ElectronicMail")
        or _text(party, "cbc:EndpointID[@schemeID='EM']"),
        contact_name=_text(party, "cac:Contact/cbc:Name"),
        contact_phone=_text(party, "cac:Contact/cbc:Telephone"),
        contact_email=_text(party, "cac:Contact/cbc:ElectronicMail"),
    )


def _ubl_address(address):
    return Party(
        street=_text(address, "cbc:StreetName"),
        zip=_text(address, "cbc:PostalZone"),
        city=_text(address, "cbc:CityName"),
        country=_text(address, "cac:Country/cbc:IdentificationCode"),
    )


def _parse_cii(root):
    invoice = EInvoice(syntax="cii")
    document = _first(root, "rsm:ExchangedDocument")
    invoice.customization = _text(
        root,
        "rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID",
    )
    invoice.number = _text(document, "ram:ID")
    invoice.kind = (
        "credit_note"
        if _text(document, "ram:TypeCode") in CREDIT_NOTE_CODES
        else "invoice"
    )
    invoice.issue_date = _cii_date(
        _text(document, "ram:IssueDateTime/udt:DateTimeString"),
    )
    invoice.notes = (
        _notes(document, "ram:IncludedNote/ram:Content") if document is not None else []
    )
    transaction = _first(root, "rsm:SupplyChainTradeTransaction")
    agreement = _first(transaction, "ram:ApplicableHeaderTradeAgreement")
    delivery = _first(transaction, "ram:ApplicableHeaderTradeDelivery")
    settlement = _first(transaction, "ram:ApplicableHeaderTradeSettlement")
    invoice.buyer_reference = _text(agreement, "ram:BuyerReference")
    invoice.seller = _cii_party(_first(agreement, "ram:SellerTradeParty"))
    invoice.buyer = _cii_party(_first(agreement, "ram:BuyerTradeParty"))
    invoice.delivery_date = _cii_date(
        _text(
            delivery,
            "ram:ActualDeliverySupplyChainEvent/ram:OccurrenceDateTime/udt:DateTimeString",
        ),
    )
    invoice.currency = _text(settlement, "ram:InvoiceCurrencyCode")
    invoice.payment_reference = _text(settlement, "ram:PaymentReference")
    ship_to = _first(delivery, "ram:ShipToTradeParty")
    invoice.delivery = _cii_party(ship_to)
    invoice.object_reference = _text(
        agreement,
        "ram:AdditionalReferencedDocument[ram:TypeCode='130']/ram:IssuerAssignedID",
    )
    means = _first(settlement, "ram:SpecifiedTradeSettlementPaymentMeans")
    invoice.iban = _text(means, "ram:PayeePartyCreditorFinancialAccount/ram:IBANID")
    invoice.account_holder = _text(
        means,
        "ram:PayeePartyCreditorFinancialAccount/ram:AccountName",
    )
    invoice.bic = _text(
        means,
        "ram:PayeeSpecifiedCreditorFinancialInstitution/ram:BICID",
    )
    terms = _first(settlement, "ram:SpecifiedTradePaymentTerms")
    invoice.payment_terms = _text(terms, "ram:Description")
    invoice.due_date = _cii_date(_text(terms, "ram:DueDateDateTime/udt:DateTimeString"))
    for part in (
        settlement.xpath("ram:ApplicableTradeTax", namespaces=NS)
        if settlement is not None
        else []
    ):
        invoice.tax_parts.append(
            TaxPart(
                rate=_optional_decimal(_text(part, "ram:RateApplicablePercent")),
                category=_text(part, "ram:CategoryCode"),
                base=_decimal(_text(part, "ram:BasisAmount")),
                tax=_decimal(_text(part, "ram:CalculatedAmount")),
            ),
        )
    total = _first(settlement, "ram:SpecifiedTradeSettlementHeaderMonetarySummation")
    invoice.net = _decimal(
        _text(total, "ram:TaxBasisTotalAmount") or _text(total, "ram:LineTotalAmount"),
    )
    invoice.tax = _decimal(
        _text(total, "ram:TaxTotalAmount"),
        _sum(part.tax for part in invoice.tax_parts),
    )
    invoice.gross = _decimal(
        _text(total, "ram:GrandTotalAmount"),
        invoice.net + invoice.tax,
    )
    invoice.prepaid = _decimal(_text(total, "ram:TotalPrepaidAmount"))
    invoice.payable = _decimal(_text(total, "ram:DuePayableAmount"), invoice.gross)
    items = (
        transaction.xpath("ram:IncludedSupplyChainTradeLineItem", namespaces=NS)
        if transaction is not None
        else []
    )
    price = (
        "ram:SpecifiedLineTradeAgreement/ram:NetPriceProductTradePrice/ram:ChargeAmount"
    )
    rate = "ram:SpecifiedLineTradeSettlement/ram:ApplicableTradeTax/ram:RateApplicablePercent"
    line_total = "ram:SpecifiedLineTradeSettlement/ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount"
    for element in items:
        quantity = _first(element, "ram:SpecifiedLineTradeDelivery/ram:BilledQuantity")
        allowance = (
            "ram:SpecifiedLineTradeSettlement/ram:SpecifiedTradeAllowanceCharge"
            "[ram:ChargeIndicator/udt:Indicator='false']"
        )
        invoice.lines.append(
            Line(
                number=_text(element, "ram:AssociatedDocumentLineDocument/ram:LineID"),
                name=_text(element, "ram:SpecifiedTradeProduct/ram:Name"),
                description=_text(element, "ram:SpecifiedTradeProduct/ram:Description"),
                seller_code=_text(
                    element,
                    "ram:SpecifiedTradeProduct/ram:SellerAssignedID",
                ),
                quantity=_decimal(quantity.text if quantity is not None else ""),
                unit=quantity.get("unitCode", "") if quantity is not None else "",
                unit_price=_decimal(_text(element, price)),
                discount=_decimal(_text(element, f"{allowance}/ram:ActualAmount")),
                discount_percent=_optional_decimal(
                    _text(element, f"{allowance}/ram:CalculationPercent"),
                ),
                discount_reason=_text(element, f"{allowance}/ram:Reason"),
                tax_rate=_optional_decimal(_text(element, rate)),
                tax_category=_text(
                    element,
                    "ram:SpecifiedLineTradeSettlement/ram:ApplicableTradeTax/ram:CategoryCode",
                ),
                net=_decimal(_text(element, line_total)),
            ),
        )
    return invoice


def _cii_party(party):
    if party is None:
        return Party()
    vat = ""
    for registration in party.xpath(
        "ram:SpecifiedTaxRegistration/ram:ID",
        namespaces=NS,
    ):
        if registration.get("schemeID") in ("VA", None):
            vat = " ".join((registration.text or "").split())
            if vat:
                break
    return Party(
        name=_text(party, "ram:Name"),
        vat=vat,
        street=_text(party, "ram:PostalTradeAddress/ram:LineOne"),
        zip=_text(party, "ram:PostalTradeAddress/ram:PostcodeCode"),
        city=_text(party, "ram:PostalTradeAddress/ram:CityName"),
        country=_text(party, "ram:PostalTradeAddress/ram:CountryID"),
        email=_text(party, "ram:URIUniversalCommunication/ram:URIID"),
        contact_name=_text(party, "ram:DefinedTradeContact/ram:PersonName"),
        contact_phone=_text(
            party,
            "ram:DefinedTradeContact/ram:TelephoneUniversalCommunication/ram:CompleteNumber",
        ),
        contact_email=_text(
            party,
            "ram:DefinedTradeContact/ram:EmailURIUniversalCommunication/ram:URIID",
        ),
    )
