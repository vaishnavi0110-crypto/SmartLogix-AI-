
import { useState } from "react";
import { createInvoice, recordPayment } from "../api";

const getFreightAmount = (order) => {
  const amount = order?.freight_price;

  return amount !== undefined && amount !== null
    ? String(amount)
    : "";
};

export default function FinanceManagement({
  orders = [],
  invoices = [],
  onRefresh,
}) {
  const [invoiceForm, setInvoiceForm] = useState({
    order_id: "",
    invoice_date: new Date().toISOString().slice(0, 10),
    due_date: "",
    total_amount: "",
    notes: "Shipping freight invoice",
  });

  const [paymentForm, setPaymentForm] = useState({
    invoice_id: "",
    amount: "",
    payment_method: "Bank Transfer",
    notes: "",
  });

  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const handleBookingChange = (e) => {
    const selectedId = e.target.value;

    const selectedOrder = orders.find(
      (order) => String(order.order_id) === String(selectedId)
    );

    setInvoiceForm((previous) => ({
      ...previous,
      order_id: selectedId,
      total_amount: selectedOrder
        ? getFreightAmount(selectedOrder)
        : "",
    }));

    setMessage("");
  };

  const handleInvoice = async (e) => {
    e.preventDefault();

    if (!invoiceForm.total_amount || Number(invoiceForm.total_amount) <= 0) {
      setMessage("Selected booking freight amount is unavailable.");
      return;
    }

    setBusy(true);
    setMessage("");

    try {
      await createInvoice({
        ...invoiceForm,
        order_id: invoiceForm.order_id,
        total_amount: Number(invoiceForm.total_amount),
      });

      setMessage("Invoice created successfully!");

      setInvoiceForm({
        order_id: "",
        invoice_date: new Date().toISOString().slice(0, 10),
        due_date: "",
        total_amount: "",
        notes: "Shipping freight invoice",
      });

      await onRefresh?.();
    } catch (error) {
      setMessage(
        error.response?.data?.detail || "Invoice creation failed."
      );
    } finally {
      setBusy(false);
    }
  };

  const handlePayment = async (e) => {
    e.preventDefault();
    setBusy(true);
    setMessage("");

    try {
      await recordPayment({
        invoice_id: Number(paymentForm.invoice_id),
        amount: Number(paymentForm.amount),
        payment_method: paymentForm.payment_method,
        notes: paymentForm.notes,
      });

      setMessage("Payment recorded successfully!");

      setPaymentForm({
        invoice_id: "",
        amount: "",
        payment_method: "Bank Transfer",
        notes: "",
      });

      await onRefresh?.();
    } catch (error) {
      setMessage(
        error.response?.data?.detail || "Payment recording failed."
      );
    } finally {
      setBusy(false);
    }
  };

  const availableInvoices = invoices.filter(
    (invoice) => Number(invoice.outstanding_amount) > 0
  );

  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
        gap: 18,
        marginTop: 24,
      }}
    >
      <section className="panel">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">FINANCE MANAGEMENT</span>
            <h3>Create Invoice</h3>
          </div>
        </div>

        <form onSubmit={handleInvoice} style={{ display: "grid", gap: 12 }}>
          <label>
            Booking
            <select
              required
              value={invoiceForm.order_id}
              onChange={handleBookingChange}
            >
              <option value="">Select Booking</option>
              {orders.map((order) => (
                <option key={order.order_id} value={order.order_id}>
                  {order.order_id} - {order.client_name || order.customer_name || "Customer"}
                </option>
              ))}
            </select>
          </label>

          <label>
            Invoice Date
            <input
              type="date"
              required
              value={invoiceForm.invoice_date}
              onChange={(e) =>
                setInvoiceForm({
                  ...invoiceForm,
                  invoice_date: e.target.value,
                })
              }
            />
          </label>

          <label>
            Due Date
            <input
              type="date"
              required
              min={invoiceForm.invoice_date}
              value={invoiceForm.due_date}
              onChange={(e) =>
                setInvoiceForm({
                  ...invoiceForm,
                  due_date: e.target.value,
                })
              }
            />
          </label>

          <label>
            Freight Amount (₹)
            <input
              type="number"
              min="1"
              step="0.01"
              required
              value={invoiceForm.total_amount}
              onChange={(e) =>
                setInvoiceForm({
                  ...invoiceForm,
                  total_amount: e.target.value,
                })
              }
            />
          </label>

          <label>
            Notes
            <input
              value={invoiceForm.notes}
              onChange={(e) =>
                setInvoiceForm({
                  ...invoiceForm,
                  notes: e.target.value,
                })
              }
            />
          </label>

          <button type="submit" disabled={busy}>
            {busy ? "Processing..." : "Create Invoice"}
          </button>
        </form>
      </section>

      <section className="panel">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">PAYMENT MANAGEMENT</span>
            <h3>Record Payment</h3>
          </div>
        </div>

        <form onSubmit={handlePayment} style={{ display: "grid", gap: 12 }}>
          <label>
            Invoice
            <select
              required
              value={paymentForm.invoice_id}
              onChange={(e) =>
                setPaymentForm({
                  ...paymentForm,
                  invoice_id: e.target.value,
                })
              }
            >
              <option value="">Select Invoice</option>
              {availableInvoices.map((invoice) => (
                <option key={invoice.id} value={invoice.id}>
                  {invoice.invoice_number} - Outstanding ₹{invoice.outstanding_amount}
                </option>
              ))}
            </select>
          </label>

          <label>
            Payment Amount (₹)
            <input
              type="number"
              min="1"
              step="0.01"
              required
              value={paymentForm.amount}
              onChange={(e) =>
                setPaymentForm({
                  ...paymentForm,
                  amount: e.target.value,
                })
              }
            />
          </label>

          <label>
            Payment Method
            <select
              value={paymentForm.payment_method}
              onChange={(e) =>
                setPaymentForm({
                  ...paymentForm,
                  payment_method: e.target.value,
                })
              }
            >
              <option>Bank Transfer</option>
              <option>UPI</option>
              <option>Cash</option>
              <option>Card</option>
              <option>Cheque</option>
            </select>
          </label>

          <label>
            Notes
            <input
              value={paymentForm.notes}
              onChange={(e) =>
                setPaymentForm({
                  ...paymentForm,
                  notes: e.target.value,
                })
              }
            />
          </label>

          <button
            type="submit"
            disabled={busy || availableInvoices.length === 0}
          >
            {busy ? "Processing..." : "Record Payment"}
          </button>
        </form>
      </section>

      {message && <p role="status">{message}</p>}
    </div>
  );
}
