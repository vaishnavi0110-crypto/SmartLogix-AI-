
import { useEffect, useState } from "react";

import {
  getClients,
  createClient,
  lookupPincode,
  createBooking,
  calculateShippingQuote,
} from "../api";

// Today's date
const getLocalDate = () => {
  const today = new Date();
  const year = today.getFullYear();
  const month = String(today.getMonth() + 1).padStart(2, "0");
  const day = String(today.getDate()).padStart(2, "0");

  return `${year}-${month}-${day}`;
};

// Initial booking form
const makeInitialForm = () => ({
  clientName: "",
  clientCode: "",
  bookingDate: getLocalDate(),
  originPincode: "",
  consigneeName: "",
  serviceType: "",
  destinationPincode: "",
  destination: "",
  zone: "",
  numberOfBoxes: "1",
  actualWeight: "",
  materialType: "General Goods",
  invoiceValue: "",
  paymentMode: "Cash",
});

const capitalizeClientName = (value) => {
  if (!value) return "";
  return value.charAt(0).toUpperCase() + value.slice(1);
};

const formatINR = (value) =>
  Number(value || 0).toLocaleString("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  });

const displayValue = (value) => {
  if (value === null || value === undefined || value === "") {
    return "â€”";
  }
  return value;
};

export default function NewEntry() {
  const [form, setForm] = useState(makeInitialForm());

  const [clients, setClients] = useState([]);
  const [saving, setSaving] = useState(false);
  const [loadingPincode, setLoadingPincode] = useState(false);

  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [calculatedFreight, setCalculatedFreight] = useState(null);

  const [bookingDetails, setBookingDetails] = useState([]);

  const invoiceValue = Number(form.invoiceValue || 0);
  const ewayBillRequired = invoiceValue > 50000;

  useEffect(() => {
    initializeBooking();
  }, []);

  // Load clients
  const initializeBooking = async () => {
    try {
      const clientData = await getClients();

      const clientList = Array.isArray(clientData)
        ? clientData
        : [];

      setClients(clientList);
    } catch (err) {
      console.error("Client loading error:", err);

      setError(
        err.response?.data?.detail ||
          "Unable to load client information."
      );
    }
  };

  const loadClients = async () => {
    try {
      const data = await getClients();
      setClients(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error("Client loading error:", err);
    }
  };

  const updateField = (field, value) => {
    setForm((previous) => ({
      ...previous,
      [field]: value,
    }));

    if (
      [
        "originPincode",
        "destinationPincode",
        "serviceType",
        "actualWeight",
        "numberOfBoxes",
        "materialType",
        "paymentMode",
      ].includes(field)
    ) {
      setCalculatedFreight(null);
    }
  };

  // Client name
  const handleClientName = (value) => {
    const name = capitalizeClientName(value);

    const matchedClient = clients.find(
      (client) =>
        client.client_name.toLowerCase() ===
        name.trim().toLowerCase()
    );

    setForm((previous) => ({
      ...previous,
      clientName: name,
      clientCode: matchedClient
        ? matchedClient.client_code
        : "",
    }));
  };

  // Resolve client
  const resolveClient = async () => {
    const name = capitalizeClientName(form.clientName.trim());

    if (!name) return null;

    const matchedClient = clients.find(
      (client) =>
        client.client_name.toLowerCase() ===
        name.toLowerCase()
    );

    if (matchedClient) {
      setForm((previous) => ({
        ...previous,
        clientName: matchedClient.client_name,
        clientCode: matchedClient.client_code,
      }));

      return matchedClient;
    }

    try {
      const result = await createClient(name);

      setForm((previous) => ({
        ...previous,
        clientName: result.client_name,
        clientCode: result.client_code,
      }));

      await loadClients();

      return result;
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to create client."
      );
      return null;
    }
  };

  // Client code
  const handleClientCode = (code) => {
    const matchedClient = clients.find(
      (client) => client.client_code === code
    );

    setForm((previous) => ({
      ...previous,
      clientCode: code,
      clientName: matchedClient
        ? matchedClient.client_name
        : previous.clientName,
    }));
  };

  // Pincode input
  const handlePincode = (field, value) => {
    const digitsOnly = value.replace(/\D/g, "").slice(0, 6);

    setForm((previous) => ({
      ...previous,
      [field]: digitsOnly,
      ...(field === "destinationPincode"
        ? { destination: "", zone: "" }
        : {}),
    }));

    setCalculatedFreight(null);
  };

  // Destination lookup
  const handleDestinationLookup = async () => {
    if (form.destinationPincode.length !== 6) return;

    setLoadingPincode(true);
    setError("");

    try {
      const result = await lookupPincode(
        form.destinationPincode
      );

      setForm((previous) => ({
        ...previous,
        destination: result.destination || "",
        zone: result.zone || "",
      }));
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to find this pincode. Please check it."
      );
    } finally {
      setLoadingPincode(false);
    }
  };

  // Calculate freight
  const calculateFreight = async () => {
    const quotePayload = {
      origin_pincode: form.originPincode,
      destination_pincode: form.destinationPincode,
      material_type: form.materialType,
      service_type: form.serviceType,
      weight_kg: Number(form.actualWeight),
      no_of_boxes: Number(form.numberOfBoxes),
      payment_mode: form.paymentMode,
    };

    const quoteData = await calculateShippingQuote(
      quotePayload
    );

    if (quoteData.message) {
      throw new Error(quoteData.message);
    }

    const results = quoteData.results || [];

    if (!results.length) {
      throw new Error(
        "Unable to calculate freight charges."
      );
    }

    const freight = Number(results[0].freight_price);

    if (!Number.isFinite(freight) || freight <= 0) {
      throw new Error(
        "Invalid freight amount returned by rate calculation."
      );
    }

    return freight;
  };

  // Validate booking
  const validateBooking = () => {
    if (form.bookingDate !== getLocalDate()) {
      return "Booking date must be today only.";
    }

    if (!/^\d{6}$/.test(form.originPincode)) {
      return "Enter a valid 6-digit Origin Pincode.";
    }

    if (!/^\d{6}$/.test(form.destinationPincode)) {
      return "Enter a valid 6-digit Destination Pincode.";
    }

    if (form.originPincode === form.destinationPincode) {
      return "Origin and destination pincodes cannot be the same.";
    }

    if (!form.clientName.trim()) {
      return "Please enter Client Name.";
    }

    if (!form.consigneeName.trim()) {
      return "Please enter Consignee Name.";
    }

    if (!form.serviceType) {
      return "Please select Service Type.";
    }

    if (!form.materialType) {
      return "Please select Material Type.";
    }

    if (!form.zone) {
      return "Please select Zone.";
    }

    if (
      !Number.isFinite(Number(form.numberOfBoxes)) ||
      Number(form.numberOfBoxes) < 1 ||
      !Number.isInteger(Number(form.numberOfBoxes))
    ) {
      return "Enter a valid whole number of boxes.";
    }

    if (
      !Number.isFinite(Number(form.actualWeight)) ||
      Number(form.actualWeight) <= 0
    ) {
      return "Enter a valid shipment weight.";
    }

    if (
      form.invoiceValue === "" ||
      !Number.isFinite(invoiceValue) ||
      invoiceValue <= 0
    ) {
      return "Please enter a valid Invoice Value greater than zero.";
    }

    return "";
  };

  // Save booking
  const handleSubmit = async (event) => {
    event.preventDefault();

    setMessage("");
    setError("");
    setBookingDetails([]);
    setCalculatedFreight(null);

    const validationError = validateBooking();

    if (validationError) {
      setError(validationError);
      return;
    }

    setSaving(true);

    try {
      const clientResult = await resolveClient();

      if (!clientResult) return;

      const freightPrice = await calculateFreight();

      setCalculatedFreight(freightPrice);

      const bookingData = {
        client_name: clientResult.client_name,
        client_code: clientResult.client_code,
        booking_date: form.bookingDate,
        origin_pincode: form.originPincode,
        consignee_name: form.consigneeName,
        service_type: form.serviceType,
        destination_pincode: form.destinationPincode,
        destination: form.destination,
        zone: form.zone,
        number_of_boxes: Number(form.numberOfBoxes),
        actual_weight: Number(form.actualWeight),
        material_type: form.materialType,
        invoice_value: invoiceValue,
        freight_price: freightPrice,
      };

      const result = await createBooking(bookingData);

      const order = result.order || {};

      const bookingId =
        result.booking_id ||
        order.order_id ||
        "";

      if (!bookingId) {
        throw new Error(
          "Booking was created, but the server did not return a Booking ID. Please check Booking List before trying again."
        );
      }

      const required =
        result.eway_bill_required ??
        order.eway_bill_required ??
        (invoiceValue > 50000);

      const details = [
        ["Booking ID", bookingId],
        [
          "Booking Status",
          order.shipment_status || "Booking Confirmed",
        ],
        [
          "Client Name",
          order.customer_name ||
            order.client_name ||
            clientResult.client_name,
        ],
        [
          "Client Code",
          order.client_code || clientResult.client_code,
        ],
        [
          "Consignee Name",
          order.consignee_name || form.consigneeName,
        ],
        [
          "Origin",
          order.origin || form.originPincode,
        ],
        [
          "Origin Pincode",
          order.origin_pincode || form.originPincode,
        ],
        [
          "Destination",
          order.destination || form.destination,
        ],
        [
          "Destination Pincode",
          order.destination_pincode ||
            form.destinationPincode,
        ],
        [
          "Service Type",
          order.shipping_type ||
            order.service_type ||
            form.serviceType,
        ],
        ["Booking Date", form.bookingDate],
        [
          "Expected Delivery",
          order.expected_delivery || "Not available",
        ],
        [
          "Number of Boxes",
          order.number_of_boxes ?? form.numberOfBoxes,
        ],
        [
          "Actual Weight",
          `${order.actual_weight ?? form.actualWeight} kg`,
        ],
        [
          "Material Type",
          order.material_type || form.materialType,
        ],
        ["Zone", order.zone || form.zone],
        [
          "Freight Charges",
          formatINR(order.freight_price ?? freightPrice),
        ],
        [
          "Invoice Value",
          formatINR(order.invoice_value ?? invoiceValue),
        ],
        [
          "E-Way Bill",
          required ? "Required" : "Not Required",
        ],
        [
          "E-Way Bill Status",
          result.eway_bill_status ||
            order.eway_bill_status ||
            (required ? "Pending" : "Not Required"),
        ],
      ];

      setBookingDetails(details);
      setMessage("Booking saved successfully!");

      // Reset booking form after successful booking creation
      setForm(makeInitialForm());

      await loadClients();
    } catch (err) {
      console.error("Booking save error:", err);

      setError(
        err.response?.data?.detail ||
          err.message ||
          "Booking could not be saved. Please try again."
      );
    } finally {
      setSaving(false);
    }
  };

  // Common styles
  const pageStyle = {
    width: "100%",
    maxWidth: "1250px",
    margin: "0 auto",
    padding: "15px 22px 25px",
    boxSizing: "border-box",
  };

  const inputStyle = {
    width: "100%",
    minHeight: "39px",
    padding: "8px 11px",
    borderRadius: "8px",
    border: "1px solid var(--border-color, #d1d5db)",
    background: "var(--input-bg, transparent)",
    color: "var(--text-primary, inherit)",
    fontSize: "12px",
    outline: "none",
    boxSizing: "border-box",
  };

  const labelStyle = {
    display: "block",
    marginBottom: "6px",
    fontSize: "11px",
    fontWeight: 650,
    color: "var(--text-primary, inherit)",
  };

  const fieldStyle = {
    display: "flex",
    flexDirection: "column",
    minWidth: 0,
  };

  const sectionStyle = {
    background: "var(--card-bg, transparent)",
    border: "1px solid var(--border-color, #e5e7eb)",
    borderRadius: "12px",
    padding: "17px 19px",
    marginBottom: "14px",
  };

  const gridStyle = {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
    gap: "14px 16px",
  };

  const sectionHeadingStyle = {
    fontSize: "16px",
    fontWeight: 750,
    margin: "0 0 17px",
    color: "var(--text-primary, inherit)",
  };

  const helperStyle = {
    color: "var(--text-secondary, #888)",
    fontSize: "10px",
    marginTop: "5px",
    lineHeight: 1.4,
  };

  return (
    <div className="new-entry-page" style={pageStyle}>
      {/* Page heading */}
      <div style={{ marginBottom: "17px" }}>
        <p
          style={{
            color: "#0d9488",
            fontWeight: 750,
            fontSize: "10px",
            letterSpacing: "1.2px",
            margin: "0 0 6px",
          }}
        >
          SMARTLOGIX / BOOKING MANAGEMENT
        </p>

        <h1
          className="entry-booking-title"
          style={{
            fontSize: "25px",
            margin: "0 0 5px",
            fontWeight: 750,
            color: "var(--text-primary, inherit)",
          }}
        >
          New Booking
        </h1>

        <p
          className="entry-description"
          style={{
            color: "var(--text-secondary, #888)",
            fontSize: "11px",
            margin: 0,
            lineHeight: 1.4,
          }}
        >
          Enter client and shipment details to create a booking
          and calculate freight charges.
        </p>
      </div>

      {/* Error message */}
      {error && (
        <div
          style={{
            padding: "11px 14px",
            marginBottom: "14px",
            borderRadius: "8px",
            background: "#fee2e2",
            color: "#991b1b",
            fontSize: "12px",
          }}
        >
          {error}
        </div>
      )}

      {/* Calculated freight */}
      {calculatedFreight !== null && (
        <div
          style={{
            padding: "13px",
            marginBottom: "14px",
            borderRadius: "9px",
            background: "#ecfdf5",
            border: "1px solid #16a34a",
            color: "#166534",
          }}
        >
          <strong style={{ fontSize: "13px", fontWeight: 800 }}>
            Calculated Freight Charges:{" "}
            {formatINR(calculatedFreight)}
          </strong>
        </div>
      )}

      {/* Booking success popup */}
      {message && (
        <div className="entry-success-overlay">
          <div className="entry-success-modal">
            <div className="entry-success-top">
              <span className="entry-success-label">
                SMARTLOGIX Â· BOOKING MANAGEMENT
              </span>

              <div className="entry-success-icon">âœ“</div>

              <h2>Booking Confirmed!</h2>
              <p>{message}</p>
            </div>

            <div className="entry-success-details">
              <div className="entry-success-details-heading">
                <span>BOOKING SUMMARY</span>
                <span className="entry-confirmed-badge">
                  CONFIRMED
                </span>
              </div>

              {bookingDetails.map(([label, value]) => (
                <div className="entry-success-row" key={label}>
                  <span>{label}</span>
                  <strong>{displayValue(value)}</strong>
                </div>
              ))}
            </div>

            <button
              type="button"
              className="entry-success-button"
              onClick={() => {
                setMessage("");
                setBookingDetails([]);
                setCalculatedFreight(null);
              }}
            >
              Continue <span>â†’</span>
            </button>

            <p className="entry-success-footer">
              SMARTLOGIX Â· GLOBAL SHIPPING INTELLIGENCE
            </p>
          </div>
        </div>
      )}

      <form onSubmit={handleSubmit}>
        {/* CLIENT INFORMATION */}
        <section className="entry-section" style={sectionStyle}>
          <h2 style={sectionHeadingStyle}>
            Client Information
          </h2>

          <div style={gridStyle}>
            <div style={fieldStyle}>
              <label style={labelStyle}>
                Client Name *
              </label>

              <input
                required
                list="client-name-options"
                placeholder="Select or type client name"
                style={inputStyle}
                value={form.clientName}
                onChange={(e) =>
                  handleClientName(e.target.value)
                }
              />

              <datalist id="client-name-options">
                {clients.map((client) => (
                  <option
                    key={client.client_code}
                    value={client.client_name}
                    label={client.client_code}
                  />
                ))}
              </datalist>

              <small style={helperStyle}>
                Select an existing client or type a new client name.
              </small>
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>
                Client Code
              </label>

              <select
                style={inputStyle}
                value={form.clientCode}
                onChange={(e) =>
                  handleClientCode(e.target.value)
                }
              >
                <option value="">Select Client Code</option>

                {clients.map((client) => (
                  <option
                    key={client.client_code}
                    value={client.client_code}
                  >
                    {client.client_code} - {client.client_name}
                  </option>
                ))}
              </select>

              <small style={helperStyle}>
                Existing client code is selected automatically. New client codes are generated when saved.
              </small>
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>
                Booking Date *
              </label>

              <input
                required
                type="date"
                min={getLocalDate()}
                max={getLocalDate()}
                style={inputStyle}
                value={form.bookingDate}
                onChange={(e) =>
                  updateField("bookingDate", e.target.value)
                }
              />

              <small style={helperStyle}>
                Only today's date is allowed.
              </small>
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>
                Origin Pincode *
              </label>

              <input
                required
                type="text"
                inputMode="numeric"
                maxLength={6}
                pattern="[0-9]{6}"
                placeholder="6-digit origin pincode"
                style={inputStyle}
                value={form.originPincode}
                onChange={(e) =>
                  handlePincode(
                    "originPincode",
                    e.target.value
                  )
                }
              />
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>
                Consignee Name *
              </label>

              <input
                required
                type="text"
                placeholder="Enter consignee name"
                style={inputStyle}
                value={form.consigneeName}
                onChange={(e) =>
                  updateField("consigneeName", e.target.value)
                }
              />
            </div>
          </div>
        </section>

        {/* SHIPMENT INFORMATION */}
        <section className="entry-section" style={sectionStyle}>
          <h2 style={sectionHeadingStyle}>
            Shipment Information
          </h2>

          <div style={gridStyle}>
            <div style={fieldStyle}>
              <label style={labelStyle}>
                Service Type *
              </label>

              <select
                required
                style={inputStyle}
                value={form.serviceType}
                onChange={(e) =>
                  updateField("serviceType", e.target.value)
                }
              >
                <option value="">Select Service Type</option>
                <option value="Air">Air</option>
                <option value="Road">Road</option>
                <option value="Train">Train</option>
              </select>
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>
                Destination Pincode *
              </label>

              <input
                required
                type="text"
                inputMode="numeric"
                maxLength={6}
                pattern="[0-9]{6}"
                placeholder="6-digit destination pincode"
                style={inputStyle}
                value={form.destinationPincode}
                onChange={(e) =>
                  handlePincode(
                    "destinationPincode",
                    e.target.value
                  )
                }
                onBlur={handleDestinationLookup}
              />

              {loadingPincode && (
                <small style={helperStyle}>
                  Finding destination...
                </small>
              )}
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>
                Destination *
              </label>

              <input
                required
                type="text"
                placeholder="Destination from pincode"
                style={inputStyle}
                value={form.destination}
                onChange={(e) =>
                  updateField("destination", e.target.value)
                }
              />
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>Zone *</label>

              <select
                required
                style={inputStyle}
                value={form.zone}
                onChange={(e) =>
                  updateField("zone", e.target.value)
                }
              >
                <option value="">Select Zone</option>
                <option value="East">East</option>
                <option value="West">West</option>
                <option value="North">North</option>
                <option value="South">South</option>
              </select>
            </div>
          </div>
        </section>

        {/* PACKAGE AND PRICING */}
        <section className="entry-section" style={sectionStyle}>
          <h2 style={sectionHeadingStyle}>
            Package & Pricing Information
          </h2>

          <div style={gridStyle}>
            <div style={fieldStyle}>
              <label style={labelStyle}>
                Number Of Boxes *
              </label>

              <input
                required
                type="number"
                min="1"
                step="1"
                placeholder="Number of boxes"
                style={inputStyle}
                value={form.numberOfBoxes}
                onChange={(e) =>
                  updateField("numberOfBoxes", e.target.value)
                }
              />
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>
                Actual Weight (kg) *
              </label>

              <input
                required
                type="number"
                min="0.01"
                step="0.01"
                placeholder="Enter actual weight"
                style={inputStyle}
                value={form.actualWeight}
                onChange={(e) =>
                  updateField("actualWeight", e.target.value)
                }
              />
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>
                Material Type *
              </label>

              <select
                required
                style={inputStyle}
                value={form.materialType}
                onChange={(e) =>
                  updateField("materialType", e.target.value)
                }
              >
                <option value="General Goods">General Goods</option>
                <option value="Electronics">Electronics</option>
                <option value="Clothing & Textiles">
                  Clothing & Textiles
                </option>
                <option value="Food & Perishables">
                  Food & Perishables
                </option>
                <option value="Fragile Items">Fragile Items</option>
                <option value="Machinery">Machinery</option>
                <option value="Chemicals">Chemicals</option>
                <option value="Pharmaceuticals">
                  Pharmaceuticals
                </option>
                <option value="Furniture">Furniture</option>
                <option value="Automotive Parts">
                  Automotive Parts
                </option>
              </select>
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>
                Mode of Payment *
              </label>

              <select
                required
                style={inputStyle}
                value={form.paymentMode}
                onChange={(e) =>
                  updateField("paymentMode", e.target.value)
                }
              >
                <option value="Cash">Cash</option>
                <option value="ToPay">ToPay</option>
                <option value="Credit">Credit</option>
              </select>
            </div>

            <div style={fieldStyle}>
              <label style={labelStyle}>
                Invoice Value (â‚¹) *
              </label>

              <input
                required
                type="number"
                min="0.01"
                step="0.01"
                placeholder="Enter invoice value"
                style={inputStyle}
                value={form.invoiceValue}
                onChange={(e) =>
                  updateField("invoiceValue", e.target.value)
                }
              />

              <small style={helperStyle}>
                Enter total invoice value in Indian Rupees.
              </small>
            </div>
          </div>

          {/* E-WAY BILL NOTICE */}
          {form.invoiceValue !== "" &&
            Number.isFinite(invoiceValue) &&
            invoiceValue > 0 && (
              <div
                style={{
                  marginTop: "17px",
                  padding: "12px 14px",
                  borderRadius: "9px",
                  border: `1px solid ${
                    ewayBillRequired ? "#f59e0b" : "#16a34a"
                  }`,
                  background: ewayBillRequired
                    ? "#fffbeb"
                    : "#f0fdf4",
                  color: ewayBillRequired
                    ? "#92400e"
                    : "#166534",
                }}
              >
                <strong
                  style={{
                    fontSize: "13px",
                    fontWeight: 800,
                    color: "#92400e",
                  }}
                >
                  {ewayBillRequired
                    ? "âš  E-Way Bill Required"
                    : "âœ“ E-Way Bill Not Required"}
                </strong>

                <p
                  className="entry-description"
                  style={{
                    margin: "5px 0 0",
                    fontSize: "11px",
                    fontWeight: 700,
                    color: "#78350f",
                  }}
                >
                  {ewayBillRequired
                    ? "Invoice value is above â‚¹50,000 under this project's configured rule."
                    : "Invoice value is â‚¹50,000 or below under this project's configured rule."}
                </p>
              </div>
            )}

          {/* FREIGHT PRICING NOTICE */}
          <div
            style={{
              marginTop: "15px",
              padding: "12px 14px",
              borderRadius: "9px",
              background: "var(--input-bg, #f8fafc)",
              border: "1px solid var(--border-color, #e5e7eb)",
            }}
          >
            <strong
              style={{
                fontSize: "13px",
                fontWeight: 800,
                color: "#1e293b",
              }}
            >
              Freight Pricing
            </strong>

            <p
              style={{
                fontSize: "11px",
                fontWeight: 700,
                color: "#334155",
                margin: "5px 0 0",
                lineHeight: 1.5,
              }}
            >
              Freight charges are calculated automatically using
              the same pricing API as Rate Search.
            </p>
          </div>
        </section>

        {/* SAVE BUTTON */}
        <div
          style={{
            display: "flex",
            justifyContent: "flex-end",
            marginTop: "4px",
            marginBottom: "12px",
          }}
        >
          <button
            type="submit"
            disabled={saving || loadingPincode}
            style={{
              minWidth: "155px",
              padding: "11px 25px",
              borderRadius: "8px",
              border: "none",
              background: "#0d9488",
              color: "#ffffff",
              fontSize: "12px",
              fontWeight: 750,
              cursor:
                saving || loadingPincode
                  ? "not-allowed"
                  : "pointer",
              opacity:
                saving || loadingPincode ? 0.7 : 1,
              boxShadow: "0 3px 9px rgba(13,148,136,0.18)",
            }}
          >
            {saving ? "Saving Booking..." : "Save Booking"}
          </button>
        </div>
      </form>
    </div>
  );
}


