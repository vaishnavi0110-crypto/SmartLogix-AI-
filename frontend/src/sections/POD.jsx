
import { useEffect, useState } from "react";
import { getOrders, getAllPOD, savePOD } from "../api";
import "./POD.css";

export default function POD() {
  const [orders, setOrders] = useState([]);
  const [podList, setPodList] = useState([]);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    order_id: "",
    receiver_name: "",
    delivery_date: new Date().toISOString().slice(0, 10),
    receiver_phone: "",
    delivery_notes: "",
    signature_data: "",
    photo: null,
  });

  const loadData = async () => {
    try {
      const [ordersData, podData] = await Promise.all([
        getOrders(),
        getAllPOD(),
      ]);

      setOrders(Array.isArray(ordersData) ? ordersData : []);
      setPodList(Array.isArray(podData) ? podData : []);
    } catch (err) {
      setError("Unable to load shipment or POD records.");
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleChange = (e) => {
    const { name, value, files } = e.target;

    setForm((previous) => ({
      ...previous,
      [name]: name === "photo" ? files?.[0] || null : value,
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setMessage("");
    setError("");

    if (!form.order_id) {
      setError("Please select a shipment.");
      return;
    }

    if (!form.receiver_name.trim()) {
      setError("Please enter receiver name.");
      return;
    }

    setLoading(true);

    try {
      await savePOD(form.order_id, {
        receiver_name: form.receiver_name,
        delivery_date: form.delivery_date,
        receiver_phone: form.receiver_phone,
        delivery_notes: form.delivery_notes,
        signature_data: form.signature_data,
        photo: form.photo,
      });

      setMessage("Proof of Delivery saved successfully!");

      setForm({
        order_id: "",
        receiver_name: "",
        delivery_date: new Date().toISOString().slice(0, 10),
        receiver_phone: "",
        delivery_notes: "",
        signature_data: "",
        photo: null,
      });

      const photoInput = document.getElementById("pod-photo");
      if (photoInput) photoInput.value = "";

      await loadData();
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to save Proof of Delivery."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="pod-page">
      <div className="pod-header">
        <div>
          <h2>Proof of Delivery</h2>
          <p>Record and manage completed shipment deliveries.</p>
        </div>
        <div className="pod-header-icon">📦</div>
      </div>

      <div className="pod-stats">
        <div className="pod-stat-card">
          <span>Total Shipments</span>
          <h2>{orders.length}</h2>
        </div>
        <div className="pod-stat-card">
          <span>Delivered Records</span>
          <h2>{podList.length}</h2>
        </div>
        <div className="pod-stat-card">
          <span>Pending POD</span>
          <h2>{Math.max(orders.length - podList.length, 0)}</h2>
        </div>
      </div>

      <div className="pod-content-card">
        <h3>Submit Delivery Confirmation</h3>
        <p className="pod-description">
          Enter receiver details and attach delivery proof.
        </p>

        {message && <div className="pod-success">{message}</div>}
        {error && <div className="pod-error">{error}</div>}

        <form onSubmit={handleSubmit} className="pod-form">
          <div className="pod-form-grid">
            <div className="pod-field">
              <label>Shipment / Order ID *</label>
              <select
                name="order_id"
                value={form.order_id}
                onChange={handleChange}
                required
              >
                <option value="">Select Shipment</option>
                {orders.map((order) => (
                  <option key={order.order_id} value={order.order_id}>
                    {order.order_id}
                  </option>
                ))}
              </select>
            </div>

            <div className="pod-field">
              <label>Receiver Name *</label>
              <input
                type="text"
                name="receiver_name"
                value={form.receiver_name}
                onChange={handleChange}
                placeholder="Enter receiver name"
                required
              />
            </div>

            <div className="pod-field">
              <label>Delivery Date *</label>
              <input
                type="date"
                name="delivery_date"
                value={form.delivery_date}
                onChange={handleChange}
                required
              />
            </div>

            <div className="pod-field">
              <label>Receiver Phone</label>
              <input
                type="tel"
                name="receiver_phone"
                value={form.receiver_phone}
                onChange={handleChange}
                placeholder="Enter phone number"
              />
            </div>

            <div className="pod-field pod-full-width">
              <label>Delivery Notes</label>
              <textarea
                name="delivery_notes"
                value={form.delivery_notes}
                onChange={handleChange}
                placeholder="Enter delivery remarks"
                rows="3"
              />
            </div>

            <div className="pod-field pod-full-width">
              <label>Receiver Signature (Type Name)</label>
              <input
                type="text"
                name="signature_data"
                value={form.signature_data}
                onChange={handleChange}
                placeholder="Enter receiver's name as confirmation"
              />
            </div>

            <div className="pod-field pod-full-width">
              <label>Delivery Photo (Optional)</label>
              <input
                id="pod-photo"
                type="file"
                name="photo"
                accept="image/png,image/jpeg,image/webp"
                onChange={handleChange}
              />
              <small>Accepted formats: JPG, PNG, WEBP. Maximum 5 MB.</small>
            </div>
          </div>

          <button className="pod-submit-btn" type="submit" disabled={loading}>
            {loading ? "Saving..." : "Save Proof of Delivery"}
          </button>
        </form>
      </div>

      <div className="pod-content-card">
        <h3>Delivery Records</h3>

        <div className="pod-table-wrapper">
          <table className="pod-table">
            <thead>
              <tr>
                <th>Order ID</th>
                <th>Receiver</th>
                <th>Delivery Date</th>
                <th>Phone</th>
                <th>Notes</th>
              </tr>
            </thead>
            <tbody>
              {podList.length > 0 ? (
                podList.map((pod) => (
                  <tr key={pod.id || pod.order_id}>
                    <td>{pod.order_id}</td>
                    <td>{pod.receiver_name}</td>
                    <td>
                      {pod.delivery_date
                        ? new Date(pod.delivery_date).toLocaleDateString()
                        : "-"}
                    </td>
                    <td>{pod.receiver_phone || "-"}</td>
                    <td>{pod.delivery_notes || "-"}</td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan="5" className="pod-empty">
                    No delivery records available.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
