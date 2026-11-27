
import { useState } from "react";
import {
  User, Ship, Search, Clock, CheckCircle, MapPin,
  Container, Mail, CalendarDays, ClipboardCheck, Anchor,
  Ruler, Weight, Boxes
} from "lucide-react";

import { searchShippingRates, createBooking } from "../api";

const originPorts = [
  "Chennai", "Mumbai", "Mundra", "Nhava Sheva", "Kolkata",
  "Visakhapatnam", "Kochi", "Tuticorin", "Kandla", "Mangalore",
  "Goa", "Pipavav", "New Delhi", "Hyderabad", "Bangalore"
];

const destinationPorts = [
  "Singapore", "Dubai", "Rotterdam", "London", "New York",
  "Los Angeles", "Hamburg", "Shanghai", "Hong Kong", "Tokyo",
  "Busan", "Colombo", "Jebel Ali", "Antwerp", "Felixstowe",
  "Bangkok", "Kuala Lumpur", "Sydney", "Melbourne", "Toronto"
];

export default function NewBooking() {
  const [form, setForm] = useState({
    customer_name: "",
    customer_email: "",
    origin: "Chennai",
    destination: "Singapore",
    container_type: "20ft",
    shipping_type: "FCL"
  });

  const [dimensions, setDimensions] = useState({
    length: "",
    width: "",
    height: "",
    boxes: "1",
    actual_weight: ""
  });

  const [rates, setRates] = useState([]);
  const [selectedRate, setSelectedRate] = useState(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [createdOrder, setCreatedOrder] = useState(null);

  const length = Number(dimensions.length);
  const width = Number(dimensions.width);
  const height = Number(dimensions.height);
  const boxes = Number(dimensions.boxes);
  const actualWeight = Number(dimensions.actual_weight);

  const hasDimensions =
    length > 0 && width > 0 && height > 0 && boxes > 0;

  const volumetricWeight = hasDimensions
    ? (length * width * height * boxes) / 5000
    : 0;

  const chargeableWeight =
    actualWeight > 0
      ? Math.max(actualWeight, volumetricWeight)
      : volumetricWeight;

  const handleChange = (e) => {
    setForm({
      ...form,
      [e.target.name]: e.target.value
    });

    setSelectedRate(null);
    setRates([]);
    setMessage("");
    setCreatedOrder(null);
  };

  const handleDimensionChange = (e) => {
    setDimensions({
      ...dimensions,
      [e.target.name]: e.target.value
    });
  };

  const handleRateSearch = async (e) => {
    e.preventDefault();

    if (form.origin === form.destination) {
      setMessage("Origin and destination cannot be the same.");
      return;
    }

    setLoading(true);
    setSelectedRate(null);
    setMessage("");
    setCreatedOrder(null);

    try {
      const data = await searchShippingRates(form);
      setRates(data.results || []);

      if (!data.results?.length) {
        setMessage("No matching demo rates found.");
      }
    } catch (error) {
      setMessage("Unable to fetch rates. Check backend connection.");
      setRates([]);
    } finally {
      setLoading(false);
    }
  };

  const handleContinue = async () => {
    if (!selectedRate) {
      setMessage("Please select a freight rate first.");
      return;
    }

    if (!form.customer_name.trim() || !form.customer_email.trim()) {
      setMessage("Please enter customer details before confirming.");
      return;
    }

    setLoading(true);
    setMessage("");

    try {
      const expectedDate = new Date(
        Date.now() + selectedRate.transit_days * 86400000
      ).toISOString().split("T")[0];

      const bookingData = {
        customer_name: form.customer_name.trim(),
        customer_email: form.customer_email.trim(),
        origin: form.origin,
        destination: form.destination,
        container_type: form.container_type,
        shipping_type: form.shipping_type,
        freight_price: selectedRate.freight_price,
        expected_delivery: expectedDate
      };

      const response = await createBooking(bookingData);

      setCreatedOrder(response.order);
      setMessage("Shipment booking confirmed successfully!");

      setRates([]);
      setSelectedRate(null);

      setForm({
        customer_name: "",
        customer_email: "",
        origin: "Chennai",
        destination: "Singapore",
        container_type: "20ft",
        shipping_type: "FCL"
      });

      setDimensions({
        length: "",
        width: "",
        height: "",
        boxes: "1",
        actual_weight: ""
      });

    } catch (error) {
      setMessage(
        error.response?.data?.detail ||
        "Booking failed. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="booking-page">

      <div className="booking-page-heading">
        <span className="booking-eyebrow">
          SMARTLOGIX / BOOKING MANAGEMENT
        </span>
        <h1>New Shipment Booking</h1>
        <p>
          Create a shipment reservation with customer details,
          route information and freight rate selection.
        </p>
      </div>

      <div className="booking-card">

        <div className="booking-card-intro">
          <div className="booking-main-icon">
            <Ship size={25} />
          </div>
          <span className="booking-card-label">
            GLOBAL SHIPPING SERVICES
          </span>
          <h2>Create Your Shipment</h2>
          <p>
            Complete the details below to find available freight rates
            and confirm your shipment.
          </p>
        </div>

        <form onSubmit={handleRateSearch}>

          <div className="booking-section-heading">
            <User size={18} />
            <div>
              <h2>Customer Information</h2>
              <p>Enter the customer contact details</p>
            </div>
          </div>

          <div className="booking-form-grid">

            <div className="booking-field">
              <label><User size={14} /> Customer Name</label>
              <input
                type="text"
                name="customer_name"
                placeholder="Enter customer name"
                value={form.customer_name}
                onChange={handleChange}
                required
              />
            </div>

            <div className="booking-field">
              <label><Mail size={14} /> Customer Email</label>
              <input
                type="email"
                name="customer_email"
                placeholder="Enter email address"
                value={form.customer_email}
                onChange={handleChange}
                required
              />
            </div>

          </div>

          <div className="booking-divider" />

          <div className="booking-section-heading">
            <Ship size={18} />
            <div>
              <h2>Shipment Details</h2>
              <p>Choose your shipping requirements</p>
            </div>
          </div>

          <div className="booking-form-grid">

            <div className="booking-field">
              <label><MapPin size={14} /> Origin Port</label>
              <select
                name="origin"
                value={form.origin}
                onChange={handleChange}
              >
                {originPorts.map(port => (
                  <option key={port} value={port}>{port}</option>
                ))}
              </select>
            </div>

            <div className="booking-field">
              <label><MapPin size={14} /> Destination Port</label>
              <select
                name="destination"
                value={form.destination}
                onChange={handleChange}
              >
                {destinationPorts.map(port => (
                  <option key={port} value={port}>{port}</option>
                ))}
              </select>
            </div>

            <div className="booking-field">
              <label><Container size={14} /> Container Size</label>
              <select
                name="container_type"
                value={form.container_type}
                onChange={handleChange}
              >
                <option value="20ft">20 FT</option>
                <option value="40ft">40 FT</option>
                <option value="LCL">LCL</option>
              </select>
            </div>

            <div className="booking-field">
              <label><Anchor size={14} /> Shipping Type</label>
              <select
                name="shipping_type"
                value={form.shipping_type}
                onChange={handleChange}
              >
                <option value="FCL">FCL</option>
                <option value="LCL">LCL</option>
              </select>
            </div>

          </div>

          <div className="booking-divider" />

          <div className="booking-section-heading">
            <Ruler size={19} />
            <div>
              <h2>Volumetric Weight Calculator</h2>
              <p>Enter package dimensions and weight to calculate chargeable weight</p>
            </div>
          </div>

          <div className="booking-form-grid">

            <div className="booking-field">
              <label><Ruler size={14} /> Length (cm)</label>
              <input
                type="number"
                name="length"
                min="0"
                step="0.01"
                placeholder="Enter length"
                value={dimensions.length}
                onChange={handleDimensionChange}
              />
            </div>

            <div className="booking-field">
              <label><Ruler size={14} /> Width (cm)</label>
              <input
                type="number"
                name="width"
                min="0"
                step="0.01"
                placeholder="Enter width"
                value={dimensions.width}
                onChange={handleDimensionChange}
              />
            </div>

            <div className="booking-field">
              <label><Ruler size={14} /> Height (cm)</label>
              <input
                type="number"
                name="height"
                min="0"
                step="0.01"
                placeholder="Enter height"
                value={dimensions.height}
                onChange={handleDimensionChange}
              />
            </div>

            <div className="booking-field">
              <label><Boxes size={14} /> Number of Boxes</label>
              <input
                type="number"
                name="boxes"
                min="1"
                step="1"
                placeholder="Number of boxes"
                value={dimensions.boxes}
                onChange={handleDimensionChange}
              />
            </div>

            <div className="booking-field">
              <label><Weight size={14} /> Actual Weight (kg)</label>
              <input
                type="number"
                name="actual_weight"
                min="0"
                step="0.01"
                placeholder="Enter actual weight"
                value={dimensions.actual_weight}
                onChange={handleDimensionChange}
              />
            </div>

          </div>

          <div className="booking-weight-results">

            <div className="booking-weight-result">
              <small>VOLUMETRIC WEIGHT</small>
              <strong>{volumetricWeight.toFixed(2)} kg</strong>
            </div>

            <div className="booking-weight-result">
              <small>ACTUAL WEIGHT</small>
              <strong>{actualWeight > 0 ? actualWeight.toFixed(2) : "0.00"} kg</strong>
            </div>

            <div className="booking-weight-result booking-chargeable">
              <small>CHARGEABLE WEIGHT</small>
              <strong>{chargeableWeight.toFixed(2)} kg</strong>
            </div>

          </div>

          <p className="booking-calculation-note">
            Formula: (Length Ã— Width Ã— Height Ã— Number of Boxes) Ã· 5000.
            Chargeable weight is the higher of actual and volumetric weight.
            Carrier-specific divisors may differ.
          </p>

          <button
            type="submit"
            className="booking-search-button"
            disabled={loading}
          >
            <Search size={16} />
            {loading ? "Searching Rates..." : "Find Available Freight Rates"}
          </button>

        </form>

        <div className="booking-demo-note">
          <CheckCircle size={14} />
          Secure Demo Environment Â· Simulated freight rate information
        </div>

      </div>

      {rates.length > 0 && (
        <div className="booking-rate-results">

          <div className="booking-results-heading">
            <div>
              <span className="booking-eyebrow">FREIGHT COMPARISON</span>
              <h2>Select Your Freight Rate</h2>
              <p>Choose one available rate to continue your booking.</p>
            </div>
            <span className="booking-rate-count">{rates.length} Options</span>
          </div>

          <div className="booking-rate-grid">

            {rates.map(rate => (
              <div
                key={rate.id}
                className={`booking-rate-card ${
                  selectedRate?.id === rate.id ? "selected" : ""
                }`}
              >

                <div className="booking-rate-card-top">
                  <span>AVAILABLE RATE</span>
                  {selectedRate?.id === rate.id && (
                    <span className="booking-selected-label">
                      <CheckCircle size={13} /> Selected
                    </span>
                  )}
                </div>

                <h3>{rate.origin} â†’ {rate.destination}</h3>

                <div className="booking-rate-price">
                  <small>FREIGHT PRICE</small>
                  <h2>
                    â‚¹{Number(rate.freight_price).toLocaleString("en-IN")}
                  </h2>
                </div>

                <div className="booking-rate-details">
                  <span><Container size={14} /> {rate.container_type}</span>
                  <span><Anchor size={14} /> {rate.shipping_type}</span>
                  <span><Clock size={14} /> {rate.transit_days} days</span>
                </div>

                <p className="booking-demo-disclaimer">
                  Simulated Demo Rate Â· Not a live carrier quote
                </p>

                <button
                  type="button"
                  className="booking-select-button"
                  onClick={() => {
                    setSelectedRate(rate);
                    setMessage("");
                  }}
                >
                  {selectedRate?.id === rate.id
                    ? "Rate Selected"
                    : "Select This Rate"}
                </button>

              </div>
            ))}

          </div>
        </div>
      )}

      {selectedRate && (
        <div className="booking-confirm-card">

          <div className="booking-summary-heading">
            <ClipboardCheck size={21} />
            <div>
              <span>FINAL REVIEW</span>
              <h2>Booking Summary</h2>
            </div>
          </div>

          <div className="booking-summary-grid">
            <div><small>Customer</small><strong>{form.customer_name}</strong></div>
            <div><small>Email Address</small><strong>{form.customer_email}</strong></div>
            <div><small>Shipping Route</small><strong>{form.origin} â†’ {form.destination}</strong></div>
            <div><small>Container</small><strong>{selectedRate.container_type}</strong></div>
            <div><small>Shipping Type</small><strong>{selectedRate.shipping_type}</strong></div>
            <div><small>Estimated Transit</small><strong>{selectedRate.transit_days} days</strong></div>
            <div><small>Volumetric Weight</small><strong>{volumetricWeight.toFixed(2)} kg</strong></div>
            <div><small>Actual Weight</small><strong>{actualWeight > 0 ? actualWeight.toFixed(2) : "0.00"} kg</strong></div>
            <div><small>Chargeable Weight</small><strong>{chargeableWeight.toFixed(2)} kg</strong></div>
          </div>

          <div className="booking-total">
            <div>
              <small>SELECTED FREIGHT PRICE</small>
              <strong>
                â‚¹{Number(selectedRate.freight_price).toLocaleString("en-IN")}
              </strong>
            </div>
          </div>

          <button
            type="button"
            className="booking-continue-button"
            onClick={handleContinue}
            disabled={loading}
          >
            <CheckCircle size={17} />
            {loading ? "Processing Booking..." : "Confirm Shipment Booking"}
          </button>

        </div>
      )}

      {createdOrder && (
        <div className="booking-success-card">

          <div className="booking-success-icon">
            <CheckCircle size={30} />
          </div>

          <span>BOOKING CONFIRMATION</span>
          <h2>Shipment Created Successfully!</h2>

          <p className="booking-success-description">
            Your shipment reservation has been saved successfully.
          </p>

          <div className="booking-success-details">
            <div><small>Order ID</small><strong>{createdOrder.order_id}</strong></div>
            <div><small>Customer</small><strong>{createdOrder.customer_name}</strong></div>
            <div><small>Route</small><strong>{createdOrder.origin} â†’ {createdOrder.destination}</strong></div>
            <div><small>Freight Price</small><strong>â‚¹{Number(createdOrder.freight_price).toLocaleString("en-IN")}</strong></div>
            <div><small>Shipment Status</small><strong>{createdOrder.shipment_status}</strong></div>
            <div><small>Expected Delivery</small><strong>{createdOrder.expected_delivery}</strong></div>
          </div>

          <div className="booking-success-footer">
            <CalendarDays size={15} />
            Keep your Order ID safe for shipment tracking.
          </div>

        </div>
      )}

      {message && (
        <p className={`booking-message ${
          createdOrder ? "success" : "error"
        }`}>
          {message}
        </p>
      )}

    </div>
  );
}


