
import { useEffect, useState } from "react";
import {
  FileText,
  RefreshCw,
  ShieldCheck,
  AlertCircle,
  Search,
  Filter,
  Eye,
  X,
  Download,
  Printer,
} from "lucide-react";
import { jsPDF } from "jspdf";

import { getEwayBills, generateEwayBill } from "../api";

const formatCurrency = (value) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(value || 0));

const EwayBillManagement = () => {
  const [bills, setBills] = useState([]);
  const [loading, setLoading] = useState(true);
  const [generatingId, setGeneratingId] = useState(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [selectedBill, setSelectedBill] = useState(null);

  const loadBills = async () => {
    try {
      setLoading(true);
      setError("");

      const data = await getEwayBills();

      setBills(
        Array.isArray(data)
          ? data
          : data.orders || data.items || []
      );
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to load E-Way Bill records. Check backend connection."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadBills();
  }, []);

  const handleGenerate = async (orderId) => {
    try {
      setGeneratingId(orderId);
      setError("");
      setSuccess("");

      const result = await generateEwayBill(orderId);

      setSuccess(
        result.message ||
          `Demo E-Way Bill generated: ${
            result.eway_bill_number || "Success"
          }`
      );

      await loadBills();
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "E-Way Bill generation failed. Please try again."
      );
    } finally {
      setGeneratingId(null);
    }
  };

  const pendingCount = bills.filter(
    (bill) =>
      bill.eway_bill_status !== "Generated" &&
      !bill.eway_bill_number
  ).length;

  const generatedCount = bills.filter(
    (bill) =>
      bill.eway_bill_status === "Generated" ||
      Boolean(bill.eway_bill_number)
  ).length;

  const filteredBills = bills.filter((bill) => {
    const search = searchTerm.toLowerCase().trim();

    const orderId = String(
      bill.id ?? bill.order_id ?? ""
    ).toLowerCase();

    const customer = String(
      bill.client_name ||
      bill.customer_name ||
      bill.customer ||
      ""
    ).toLowerCase();

    const destination = String(
      bill.destination || ""
    ).toLowerCase();

    const billNumber = String(
      bill.eway_bill_number || ""
    ).toLowerCase();

    const matchesSearch =
      orderId.includes(search) ||
      customer.includes(search) ||
      destination.includes(search) ||
      billNumber.includes(search);

    const isGenerated =
      bill.eway_bill_status === "Generated" ||
      Boolean(bill.eway_bill_number);

    const matchesStatus =
      statusFilter === "All" ||
      (statusFilter === "Generated" && isGenerated) ||
      (statusFilter === "Pending" && !isGenerated);

    return matchesSearch && matchesStatus;
  });

  // Create Demo PDF
  const createBillPDF = (bill, shouldPrint = false) => {
    const doc = new jsPDF();

    const orderId = bill.id ?? bill.order_id ?? "-";
    const customer =
      bill.client_name ||
      bill.customer_name ||
      bill.customer ||
      "-";

    const isGenerated =
      bill.eway_bill_status === "Generated" ||
      Boolean(bill.eway_bill_number);

    if (!isGenerated) {
      setError("Generate the demo bill before downloading or printing.");
      return;
    }

    const billNumber = bill.eway_bill_number || "Not Available";

    doc.setFillColor(15, 39, 71);
    doc.rect(0, 0, 210, 42, "F");

    doc.setTextColor(255, 255, 255);
    doc.setFontSize(20);
    doc.setFont("helvetica", "bold");
    doc.text("SMARTLOGIX", 15, 18);

    doc.setFontSize(10);
    doc.setFont("helvetica", "normal");
    doc.text("GLOBAL SHIPPING INTELLIGENCE", 15, 26);

    doc.setFontSize(15);
    doc.text("DEMO E-WAY BILL", 15, 36);

    doc.setTextColor(200, 40, 40);
    doc.setFontSize(24);
    doc.setFont("helvetica", "bold");
    doc.text("DEMO", 160, 23);

    doc.setTextColor(30, 41, 59);
    doc.setFontSize(11);
    doc.setFont("helvetica", "normal");

    doc.text(`Booking ID: ${orderId}`, 15, 58);
    doc.text(`Customer: ${customer}`, 15, 72);
    doc.text(`Destination: ${bill.destination || "-"}`, 15, 86);
    doc.text(
      `Invoice Value: ${formatCurrency(bill.invoice_value)}`,
      15,
      100
    );
    doc.text(`Status: Generated (Demo)`, 15, 114);

    doc.setFont("helvetica", "bold");
    doc.text("E-Way Bill Number:", 15, 132);

    doc.setFont("helvetica", "normal");
    doc.text(String(billNumber), 15, 141);

    doc.setDrawColor(200, 200, 200);
    doc.line(15, 155, 195, 155);

    doc.setTextColor(180, 35, 35);
    doc.setFont("helvetica", "bold");
    doc.setFontSize(12);
    doc.text("IMPORTANT DEMO NOTICE", 15, 170);

    doc.setTextColor(70, 70, 70);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(10);

    const notice =
      "This document is generated only for the SMARTLOGIX project demonstration. It is NOT an official GST government E-Way Bill and cannot be used for legal transportation or tax compliance.";

    const lines = doc.splitTextToSize(notice, 175);
    doc.text(lines, 15, 180);

    doc.setFontSize(9);
    doc.text(
      "SMARTLOGIX | Project Demonstration",
      15,
      270
    );

    const fileName = `Demo_Eway_Bill_${orderId}.pdf`;

    if (shouldPrint) {
      const blobUrl = URL.createObjectURL(
        doc.output("blob")
      );

      const printWindow = window.open(blobUrl, "_blank");

      if (!printWindow) {
        URL.revokeObjectURL(blobUrl);
        setError("Allow pop-ups in your browser to print the PDF.");
        return;
      }

      printWindow.addEventListener("load", () => {
        printWindow.focus();
        printWindow.print();
        setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
      }, { once: true });

      setSuccess("Demo bill opened for printing.");
    } else {
      doc.save(fileName);
      setSuccess("Demo E-Way Bill PDF downloaded successfully.");
    }
  };

  return (
    <div className="eway-page">

      {/* HEADER */}
      <div className="eway-header">
        <div>
          <h1>E-Way Bill Management</h1>
          <p>Manage invoice-based E-Way Bill requirements.</p>
        </div>

        <button
          onClick={loadBills}
          disabled={loading}
          className="eway-refresh-btn"
        >
          <RefreshCw size={16} />
          Refresh
        </button>
      </div>

      {/* DEMO NOTICE */}
      <div className="eway-demo-notice">
        <AlertCircle size={18} />
        <div>
          <strong>Project Demo Mode</strong>
          <p>
            Generated E-Way Bill numbers are simulated for this project.
            They are NOT official GST government E-Way Bills.
          </p>
        </div>
      </div>

      {/* SUMMARY CARDS */}
      <div className="eway-summary-grid">
        <div className="eway-summary-card total">
          <p>Total Required Bills</p>
          <h2>{bills.length}</h2>
        </div>

        <div className="eway-summary-card pending">
          <p>Pending Generation</p>
          <h2>{pendingCount}</h2>
        </div>

        <div className="eway-summary-card generated">
          <p>Generated Bills</p>
          <h2>{generatedCount}</h2>
        </div>
      </div>

      {error && <div className="eway-error">{error}</div>}
      {success && <div className="eway-success">{success}</div>}

      {/* SEARCH AND FILTER */}
      <div
        style={{
          display: "flex",
          gap: "12px",
          marginBottom: "20px",
          flexWrap: "wrap",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "10px",
            flex: "1",
            minWidth: "220px",
            padding: "0 14px",
            border: "1px solid #d1d5db",
            borderRadius: "8px",
            background: "#ffffff",
          }}
        >
          <Search size={18} color="#64748b" />
          <input
            type="text"
            placeholder="Search Booking ID, Customer, Destination..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            style={{
              width: "100%",
              padding: "13px 0",
              border: "none",
              outline: "none",
              background: "transparent",
              color: "#111827",
            }}
          />
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <Filter size={18} />
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            style={{
              padding: "13px 16px",
              border: "1px solid #d1d5db",
              borderRadius: "8px",
              background: "#ffffff",
              color: "#111827",
            }}
          >
            <option value="All">All Status</option>
            <option value="Pending">Pending</option>
            <option value="Generated">Generated</option>
          </select>
        </div>
      </div>

      {/* TABLE */}
      <div className="eway-table-panel">
        <div className="eway-table-heading">
          <FileText size={21} />
          <h2>E-Way Bill Records</h2>
          <span>{filteredBills.length} Records</span>
        </div>

        {loading ? (
          <div className="eway-empty">
            Loading E-Way Bill records...
          </div>
        ) : filteredBills.length === 0 ? (
          <div className="eway-empty">
            <ShieldCheck size={36} />
            <h3>No matching E-Way Bill records found</h3>
            <p>Try changing your search or status filter.</p>
          </div>
        ) : (
          <div className="eway-table-scroll">
            <table className="eway-table">
              <thead>
                <tr>
                  <th>Booking ID</th>
                  <th>Customer</th>
                  <th>Destination</th>
                  <th>Invoice Value</th>
                  <th>Status</th>
                  <th>E-Way Bill Number</th>
                  <th>Action</th>
                </tr>
              </thead>

              <tbody>
                {filteredBills.map((bill) => {
                  const orderId = bill.order_id;

                  const isGenerated =
                    bill.eway_bill_status === "Generated" ||
                    Boolean(bill.eway_bill_number);

                  return (
                    <tr key={orderId}>
                      <td className="eway-booking-id">{orderId}</td>

                      <td>
                        {bill.client_name ||
                          bill.customer_name ||
                          bill.customer ||
                          "-"}
                      </td>

                      <td>{bill.destination || "-"}</td>

                      <td className="eway-invoice">
                        {formatCurrency(bill.invoice_value)}
                      </td>

                      <td>
                        <span
                          className={`eway-status ${
                            isGenerated ? "is-generated" : "is-pending"
                          }`}
                        >
                          {isGenerated ? "Generated" : "Pending"}
                        </span>
                      </td>

                      <td className="eway-number">
                        {bill.eway_bill_number || "Not Generated"}
                      </td>

                      <td>
                        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                          <button
                            onClick={() => setSelectedBill(bill)}
                            style={{
                              display: "inline-flex",
                              alignItems: "center",
                              gap: "5px",
                              padding: "8px 11px",
                              border: "1px solid #2563eb",
                              borderRadius: "6px",
                              background: "#eff6ff",
                              color: "#1d4ed8",
                              cursor: "pointer",
                            }}
                          >
                            <Eye size={15} />
                            View
                          </button>

                          {!isGenerated && (
                            <button
                              onClick={() => handleGenerate(orderId)}
                              disabled={generatingId !== null}
                              className="eway-generate-btn"
                            >
                              {generatingId === orderId
                                ? "Generating..."
                                : "Generate Demo Bill"}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* DETAILS POPUP */}
      {selectedBill && (
        <div
          onClick={() => setSelectedBill(null)}
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 9999,
            background: "rgba(15, 23, 42, 0.65)",
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
            padding: "20px",
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              width: "100%",
              maxWidth: "550px",
              maxHeight: "85vh",
              overflowY: "auto",
              background: "#ffffff",
              borderRadius: "14px",
              padding: "25px",
              boxShadow: "0 20px 50px rgba(0,0,0,0.2)",
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: "20px",
              }}
            >
              <h2 style={{ margin: 0, color: "#111827" }}>
                <FileText size={21} style={{ verticalAlign: "middle" }} />{" "}
                E-Way Bill Details
              </h2>

              <button
                onClick={() => setSelectedBill(null)}
                aria-label="Close details"
                style={{
                  border: "none",
                  background: "transparent",
                  cursor: "pointer",
                }}
              >
                <X size={23} />
              </button>
            </div>

            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 1fr",
                gap: "16px",
              }}
            >
              {[
                ["Booking ID", selectedBill.id ?? selectedBill.order_id],
                [
                  "Customer",
                  selectedBill.client_name ||
                    selectedBill.customer_name ||
                    selectedBill.customer ||
                    "-",
                ],
                ["Destination", selectedBill.destination || "-"],
                ["Invoice Value", formatCurrency(selectedBill.invoice_value)],
                [
                  "Status",
                  selectedBill.eway_bill_status ||
                    (selectedBill.eway_bill_number ? "Generated" : "Pending"),
                ],
                [
                  "E-Way Bill Number",
                  selectedBill.eway_bill_number || "Not Generated",
                ],
              ].map(([label, value]) => (
                <div
                  key={label}
                  style={{
                    padding: "13px",
                    borderRadius: "8px",
                    background: "#f8fafc",
                    border: "1px solid #e2e8f0",
                    minWidth: 0,
                  }}
                >
                  <p style={{ margin: "0 0 7px", fontSize: "12px", color: "#64748b" }}>
                    {label}
                  </p>
                  <strong style={{ color: "#0f172a", overflowWrap: "anywhere" }}>
                    {value}
                  </strong>
                </div>
              ))}
            </div>

            <p
              style={{
                marginTop: "20px",
                padding: "12px",
                background: "#fff7ed",
                color: "#9a3412",
                borderRadius: "8px",
                fontSize: "13px",
              }}
            >
              Demo record only. This is not an official GST government E-Way Bill.
            </p>

            {(selectedBill.eway_bill_status === "Generated" ||
              Boolean(selectedBill.eway_bill_number)) && (
              <div style={{ display: "flex", gap: "10px", marginTop: "15px", flexWrap: "wrap" }}>
                <button
                  onClick={() => createBillPDF(selectedBill, false)}
                  style={{
                    flex: 1,
                    minWidth: "150px",
                    display: "flex",
                    justifyContent: "center",
                    alignItems: "center",
                    gap: "8px",
                    padding: "12px",
                    background: "#1d4ed8",
                    color: "#ffffff",
                    border: "none",
                    borderRadius: "8px",
                    cursor: "pointer",
                  }}
                >
                  <Download size={17} />
                  Download PDF
                </button>

                <button
                  onClick={() => createBillPDF(selectedBill, true)}
                  style={{
                    flex: 1,
                    minWidth: "150px",
                    display: "flex",
                    justifyContent: "center",
                    alignItems: "center",
                    gap: "8px",
                    padding: "12px",
                    background: "#0f766e",
                    color: "#ffffff",
                    border: "none",
                    borderRadius: "8px",
                    cursor: "pointer",
                  }}
                >
                  <Printer size={17} />
                  Print Bill
                </button>
              </div>
            )}

            <button
              onClick={() => setSelectedBill(null)}
              style={{
                width: "100%",
                padding: "12px",
                marginTop: "12px",
                background: "#e2e8f0",
                color: "#0f172a",
                border: "none",
                borderRadius: "8px",
                cursor: "pointer",
              }}
            >
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default EwayBillManagement;


