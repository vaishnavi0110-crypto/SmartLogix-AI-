
import { useState } from "react";
import {
  Search,
  Ship,
  CheckCircle,
  Clock,
  Package,
  MapPin,
  CalendarDays,
  User,
  Activity,
} from "lucide-react";
import { getOrderById } from "../api";

const milestones = [
  "Booking Confirmed",
  "Dispatched",
  "In Transit",
  "Delivered",
];

export default function Tracking() {
  const [orderId, setOrderId] = useState("");
  const [order, setOrder] = useState(null);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  const handleTrack = async (e) => {
    e.preventDefault();

    if (!orderId.trim()) {
      setMessage("Please enter a valid Order ID.");
      return;
    }

    setLoading(true);
    setOrder(null);
    setMessage("");

    try {
      const data = await getOrderById(orderId.trim());
      setOrder(data);
    } catch {
      setMessage("Order ID not found. Please check the ID and try again.");
    } finally {
      setLoading(false);
    }
  };

  const currentStep = order
    ? milestones.indexOf(order.shipment_status)
    : -1;

  return (
    <div className="tracking-page">

      {/* PAGE HEADING */}
      <div className="tracking-page-heading">
        <span className="tracking-eyebrow">
          SMARTLOGIX / SHIPMENT TRACKING
        </span>

        <h1>Track Your Shipment</h1>

        <p>
          Monitor your shipment location, current status, and
          expected delivery details in one place.
        </p>
      </div>

      {/* TRACKING SEARCH CARD */}
      <div className="tracking-card">

        <div className="tracking-card-icon">
          <Ship size={25} />
        </div>

        <span className="tracking-card-label">
          SHIPMENT TRACKING
        </span>

        <h2>Where is your shipment?</h2>

        <p className="tracking-card-description">
          Enter your unique Order ID below to view the latest
          shipment status and delivery progress.
        </p>

        <form
          onSubmit={handleTrack}
          className="tracking-form"
        >
          <label htmlFor="tracking-order-id">
            Enter Your Booking ID
          </label>

          <div className="tracking-input-wrap">
            <Package size={19} />

            <input
              id="tracking-order-id"
              type="text"
              value={orderId}
              onChange={(e) => setOrderId(e.target.value)}
              placeholder="Example: SLX-20261122-0036"
              required
            />
          </div>

          <button type="submit" disabled={loading}>
            <Search size={18} />
            {loading ? "Tracking Shipment..." : "Track Shipment"}
          </button>
        </form>

        <div className="tracking-help">
          <CheckCircle size={15} />
          <span>
            Enter the Order ID received after booking confirmation.
          </span>
        </div>
      </div>

      {/* ERROR MESSAGE */}
      {message && (
        <div className="tracking-message">
          {message}
        </div>
      )}

      {/* SHIPMENT RESULT */}
      {order && (
        <div className="tracking-result">

          <div className="tracking-result-heading">
            <div>
              <span className="tracking-eyebrow">
                TRACKING INFORMATION
              </span>
              <h2>Shipment Details</h2>
            </div>

            <span className="tracking-status">
              {order.shipment_status}
            </span>
          </div>

          <div className="tracking-details-grid">

            <div className="tracking-detail-item">
              <Package size={19} />
              <div>
                <small>Order ID</small>
                <strong>{order.order_id}</strong>
              </div>
            </div>

            <div className="tracking-detail-item">
              <User size={19} />
              <div>
                <small>Customer</small>
                <strong>{order.customer_name}</strong>
              </div>
            </div>

            <div className="tracking-detail-item">
              <MapPin size={19} />
              <div>
                <small>Shipping Route</small>
                <strong>
                  {order.origin} â†’ {order.destination}
                </strong>
              </div>
            </div>

            <div className="tracking-detail-item">
              <CalendarDays size={19} />
              <div>
                <small>Expected Delivery</small>
                <strong>{order.expected_delivery}</strong>
              </div>
            </div>

          </div>

          <div className="tracking-progress-section">

            <div className="tracking-progress-heading">
              <div>
                <Activity size={20} />
                <h2>Shipment Progress</h2>
              </div>
              <span>Delivery Timeline</span>
            </div>

            {order.shipment_status === "Delayed" ? (
              <div className="tracking-delayed">
                <Clock size={21} />
                Shipment is currently marked as Delayed.
              </div>
            ) : (
              <div className="tracking-timeline">
                {milestones.map((step, index) => (
                  <div
                    className={`tracking-step ${
                      index <= currentStep ? "completed" : ""
                    }`}
                    key={step}
                  >
                    <div className="tracking-step-icon">
                      {index <= currentStep ? (
                        <CheckCircle size={25} />
                      ) : (
                        <Clock size={25} />
                      )}
                    </div>

                    <span>{step}</span>
                  </div>
                ))}
              </div>
            )}

          </div>
        </div>
      )}

    </div>
  );
}


