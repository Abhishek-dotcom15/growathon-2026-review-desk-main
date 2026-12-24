"""Versioned category definitions and human-owned improvement proposals."""

TAXONOMY_VERSION = "retail-1"
CATEGORIES = {
    "delivery": ("Delivery", "Fulfillment lead", "Compare promised and actual arrival dates for the cited orders. Check which handoff introduced a delay.", "Delivery complaint share in the next comparable batch"),
    "packaging": ("Packaging", "Packing lead", "Inspect packing materials and handling for the cited packaging symptoms.", "Packaging complaint share in the next comparable batch"),
    "product": ("Product", "Merchandising lead", "Compare the cited item and its listing against the reported quality or fit issue.", "Product complaint share in the next comparable batch"),
    "checkout": ("Checkout", "Storefront lead", "Repeat the reported checkout step in the shop’s test environment and record where progress stops.", "Share of reviews reporting blocked checkout in the next comparable batch"),
    "price_billing": ("Price and billing", "Billing lead", "Compare the reported price or fee with the checkout display and authorized billing record.", "Billing complaint share in the next comparable batch"),
    "returns_refunds": ("Returns and refunds", "Returns lead", "Trace the reported return stage and check the timing promised to the customer.", "Returns and refunds complaint share in the next comparable batch"),
    "support": ("Customer support", "Support lead", "Review the cited service experience and the documented response process with the support lead.", "Support complaint share in the next comparable batch"),
    "other": ("Other or general", "Shop owner", "Read the cited experiences and decide whether a recurring issue needs a more specific category.", "Number of general complaints reviewed before the next taxonomy revision"),
}
