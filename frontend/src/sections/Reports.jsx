
import { useEffect, useMemo, useState } from "react";
import { getOrders } from "../api";
import "./Reports.css";

const PAGE_SIZE = 10;

const getStatus = (order) =>
  order.shipment_status || order.status || "Unknown";

const getDate = (order) =>
  order.booking_date ||
  order.created_at ||
  order.createdAt ||
  order.date ||
  "";

const getCustomer = (order) =>
  order.customer_name ||
  order.client_name ||
  order.consignee_name ||
  "-";

const getOrderId = (order) =>
  order.order_id || order.booking_id || order.id || "-";

const getFreight = (order) => {
  const value = Number(
    order.freight_price ?? order.freight_amount ?? order.amount ?? 0
  );
  return Number.isFinite(value) ? value : 0;
};

const formatDate = (value) => {
  if (!value) return "-";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);

  return date.toLocaleDateString("en-IN");
};

const escapeCsv = (value) =>
  `"${String(value ?? "").replace(/"/g, '""')}"`;

export default function Reports() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("All Statuses");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const [sortField, setSortField] = useState("date");
  const [sortDirection, setSortDirection] = useState("desc");
  const [currentPage, setCurrentPage] = useState(1);

  const loadReports = async () => {
    setLoading(true);
    setError("");

    try {
      const data = await getOrders();
      setOrders(Array.isArray(data) ? data : []);
      setCurrentPage(1);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to load shipment reports."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadReports();
  }, []);

  const statusOptions = useMemo(() => {
    const values = [
      ...new Set(orders.map((order) => getStatus(order))),
    ];

    return values.sort((a, b) => a.localeCompare(b));
  }, [orders]);

  const stats = useMemo(() => {
    const delivered = orders.filter((order) =>
      getStatus(order).toLowerCase().includes("delivered")
    ).length;

    const inTransit = orders.filter((order) =>
      getStatus(order).toLowerCase().includes("transit")
    ).length;

    const awaitingDispatch = orders.filter((order) => {
      const status = getStatus(order).toLowerCase();
      return (
        status.includes("booking confirmed") ||
        status.includes("pending")
      );
    }).length;

    return {
      total: orders.length,
      delivered,
      inTransit,
      awaitingDispatch,
    };
  }, [orders]);

  const filteredOrders = useMemo(() => {
    const searchText = search.trim().toLowerCase();

    const filtered = orders.filter((order) => {
      const status = getStatus(order);
      const orderDate = getDate(order);

      const searchableText = [
        getOrderId(order),
        getCustomer(order),
        order.origin,
        order.destination,
        order.origin_pincode,
        order.destination_pincode,
        status,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();

      const matchesSearch =
        !searchText || searchableText.includes(searchText);

      const matchesStatus =
        statusFilter === "All Statuses" ||
        status === statusFilter;

      let matchesDate = true;

      if (fromDate || toDate) {
        if (!orderDate) {
          matchesDate = false;
        } else {
          const date = new Date(orderDate);

          if (Number.isNaN(date.getTime())) {
            matchesDate = false;
          } else {
            const dateKey = [
              date.getFullYear(),
              String(date.getMonth() + 1).padStart(2, "0"),
              String(date.getDate()).padStart(2, "0"),
            ].join("-");

            if (fromDate && dateKey < fromDate) {
              matchesDate = false;
            }

            if (toDate && dateKey > toDate) {
              matchesDate = false;
            }
          }
        }
      }

      return matchesSearch && matchesStatus && matchesDate;
    });

    const sorted = [...filtered].sort((a, b) => {
      let first;
      let second;

      if (sortField === "date") {
        first = new Date(getDate(a) || 0).getTime();
        second = new Date(getDate(b) || 0).getTime();
      } else if (sortField === "customer") {
        first = getCustomer(a).toLowerCase();
        second = getCustomer(b).toLowerCase();
      } else if (sortField === "status") {
        first = getStatus(a).toLowerCase();
        second = getStatus(b).toLowerCase();
      } else if (sortField === "freight") {
        first = getFreight(a);
        second = getFreight(b);
      } else {
        first = String(getOrderId(a)).toLowerCase();
        second = String(getOrderId(b)).toLowerCase();
      }

      if (first < second) return sortDirection === "asc" ? -1 : 1;
      if (first > second) return sortDirection === "asc" ? 1 : -1;
      return 0;
    });

    return sorted;
  }, [
    orders,
    search,
    statusFilter,
    fromDate,
    toDate,
    sortField,
    sortDirection,
  ]);

  const totalPages = Math.max(
    1,
    Math.ceil(filteredOrders.length / PAGE_SIZE)
  );

  const safePage = Math.min(currentPage, totalPages);

  const paginatedOrders = filteredOrders.slice(
    (safePage - 1) * PAGE_SIZE,
    safePage * PAGE_SIZE
  );

  const changeSort = (field) => {
    if (sortField === field) {
      setSortDirection((current) =>
        current === "asc" ? "desc" : "asc"
      );
    } else {
      setSortField(field);
      setSortDirection(field === "date" ? "desc" : "asc");
    }

    setCurrentPage(1);
  };

  const clearFilters = () => {
    setSearch("");
    setStatusFilter("All Statuses");
    setFromDate("");
    setToDate("");
    setCurrentPage(1);
  };

  const handleDownload = () => {
    const headers = [
      "Order ID",
      "Customer",
      "Customer Email",
      "Origin",
      "Destination",
      "Booking Date",
      "Freight Price",
      "Shipment Status",
    ];

    const rows = filteredOrders.map((order) => [
      getOrderId(order),
      getCustomer(order),
      order.customer_email || "",
      order.origin || order.origin_pincode || "",
      order.destination || order.destination_pincode || "",
      getDate(order),
      getFreight(order),
      getStatus(order),
    ]);

    const csvContent = [
      headers.map(escapeCsv).join(","),
      ...rows.map((row) => row.map(escapeCsv).join(",")),
    ].join("\r\n");

    const blob = new Blob(
      ["\uFEFF", csvContent],
      { type: "text/csv;charset=utf-8;" }
    );

    const fileUrl = window.URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = fileUrl;
    link.download = "SMARTLOGIX_Filtered_Shipment_Report.csv";

    document.body.appendChild(link);
    link.click();
    link.remove();

    window.URL.revokeObjectURL(fileUrl);
  };

  const statusClass = (status) => {
    const value = status.toLowerCase();

    if (value.includes("delivered")) return "delivered";
    if (value.includes("transit")) return "transit";
    if (value.includes("dispatched")) return "dispatched";
    if (value.includes("cancel")) return "cancelled";
    if (value.includes("pending") || value.includes("booking")) {
      return "pending";
    }

    return "other";
  };

  return (
    <div className="reports-page">
      <div className="reports-header">
        <div>
          <h2>Shipment Operations & Reports</h2>
          <p>
            Search, filter and export SMARTLOGIX shipment records.
          </p>
        </div>

        <button
          className="reports-download-btn"
          onClick={handleDownload}
          disabled={loading || filteredOrders.length === 0}
        >
          â†“ Export Filtered CSV
        </button>
      </div>

      {error && <div className="reports-error">{error}</div>}

      {loading ? (
        <div className="reports-loading">Loading shipment reports...</div>
      ) : (
        <>
          {/* OPERATIONAL KPI CARDS */}
          <div className="reports-section-heading">
            <h3>Operational Summary</h3>
            <span>{orders.length} total records</span>
          </div>

          <div className="reports-kpi-grid">
            <div className="reports-kpi-card">
              <span>Total Shipments</span>
              <h2>{stats.total.toLocaleString("en-IN")}</h2>
            </div>

            <div className="reports-kpi-card">
              <span>Delivered</span>
              <h2>{stats.delivered.toLocaleString("en-IN")}</h2>
            </div>

            <div className="reports-kpi-card">
              <span>In Transit</span>
              <h2>{stats.inTransit.toLocaleString("en-IN")}</h2>
            </div>

            <div className="reports-kpi-card">
              <span>Awaiting Dispatch</span>
              <h2>{stats.awaitingDispatch.toLocaleString("en-IN")}</h2>
            </div>
          </div>

          {/* FILTERS */}
          <div className="reports-panel reports-filter-panel">
            <div className="reports-panel-heading">
              <div>
                <h3>Find Shipment Records</h3>
                <p>Use the filters to narrow down operational records.</p>
              </div>

              <button
                className="reports-clear-btn"
                onClick={clearFilters}
              >
                Clear Filters
              </button>
            </div>

            <div className="reports-filters-grid">
              <div className="reports-filter-field reports-search-field">
                <label htmlFor="report-search">
                  Search Shipment
                </label>
                <input
                  id="report-search"
                  type="text"
                  placeholder="Order ID, customer, route..."
                  value={search}
                  onChange={(event) => {
                    setSearch(event.target.value);
                    setCurrentPage(1);
                  }}
                />
              </div>

              <div className="reports-filter-field">
                <label htmlFor="report-status">
                  Shipment Status
                </label>
                <select
                  id="report-status"
                  value={statusFilter}
                  onChange={(event) => {
                    setStatusFilter(event.target.value);
                    setCurrentPage(1);
                  }}
                >
                  <option value="All Statuses">All Statuses</option>
                  {statusOptions.map((status) => (
                    <option key={status} value={status}>
                      {status}
                    </option>
                  ))}
                </select>
              </div>

              <div className="reports-filter-field">
                <label htmlFor="report-from-date">
                  From Date
                </label>
                <input
                  id="report-from-date"
                  type="date"
                  value={fromDate}
                  max={toDate || undefined}
                  onChange={(event) => {
                    setFromDate(event.target.value);
                    setCurrentPage(1);
                  }}
                />
              </div>

              <div className="reports-filter-field">
                <label htmlFor="report-to-date">
                  To Date
                </label>
                <input
                  id="report-to-date"
                  type="date"
                  value={toDate}
                  min={fromDate || undefined}
                  onChange={(event) => {
                    setToDate(event.target.value);
                    setCurrentPage(1);
                  }}
                />
              </div>
            </div>
          </div>

          {/* SHIPMENT TABLE */}
          <div className="reports-panel reports-table-panel">
            <div className="reports-panel-heading">
              <div>
                <h3>Shipment Records</h3>
                <p>
                  Operational shipment details with sorting and pagination.
                </p>
              </div>

              <span className="reports-record-count">
                {filteredOrders.length} matching records
              </span>
            </div>

            <div className="reports-table-wrapper">
              <table className="reports-table reports-advanced-table">
                <thead>
                  <tr>
                    <th>
                      <button onClick={() => changeSort("order")}>
                        Order ID
                      </button>
                    </th>
                    <th>
                      <button onClick={() => changeSort("customer")}>
                        Customer
                      </button>
                    </th>
                    <th>Origin</th>
                    <th>Destination</th>
                    <th>
                      <button onClick={() => changeSort("date")}>
                        Booking Date
                      </button>
                    </th>
                    <th>
                      <button onClick={() => changeSort("freight")}>
                        Freight
                      </button>
                    </th>
                    <th>
                      <button onClick={() => changeSort("status")}>
                        Status
                      </button>
                    </th>
                  </tr>
                </thead>

                <tbody>
                  {paginatedOrders.length > 0 ? (
                    paginatedOrders.map((order, index) => (
                      <tr key={getOrderId(order) + "-" + index}>
                        <td>{getOrderId(order)}</td>
                        <td>{getCustomer(order)}</td>
                        <td>
                          {order.origin || order.origin_pincode || "-"}
                        </td>
                        <td>
                          {order.destination ||
                            order.destination_pincode ||
                            "-"}
                        </td>
                        <td>{formatDate(getDate(order))}</td>
                        <td>
                          â‚¹{getFreight(order).toLocaleString("en-IN")}
                        </td>
                        <td>
                          <span
                            className={`reports-status-badge ${statusClass(
                              getStatus(order)
                            )}`}
                          >
                            {getStatus(order)}
                          </span>
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan="7" className="reports-empty">
                        No shipment records match your filters.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div className="reports-pagination">
              <span>
                Showing{" "}
                {filteredOrders.length === 0
                  ? 0
                  : (safePage - 1) * PAGE_SIZE + 1}
                {" "}to{" "}
                {Math.min(safePage * PAGE_SIZE, filteredOrders.length)}
                {" "}of {filteredOrders.length} records
              </span>

              <div className="reports-pagination-actions">
                <button
                  onClick={() =>
                    setCurrentPage((page) => Math.max(1, page - 1))
                  }
                  disabled={safePage <= 1}
                >
                  Previous
                </button>

                <strong>
                  {safePage} / {totalPages}
                </strong>

                <button
                  onClick={() =>
                    setCurrentPage((page) =>
                      Math.min(totalPages, page + 1)
                    )
                  }
                  disabled={safePage >= totalPages}
                >
                  Next
                </button>
              </div>
            </div>
          </div>

          {/* REPORT INFORMATION */}
          <div className="reports-panel reports-summary-panel">
            <h3>Report Information</h3>
            <p>SMARTLOGIX shipment operations report</p>

            <div className="reports-info-row">
              <span>Total Shipment Records</span>
              <strong>{orders.length}</strong>
            </div>

            <div className="reports-info-row">
              <span>Filtered Records</span>
              <strong>{filteredOrders.length}</strong>
            </div>

            <div className="reports-info-row">
              <span>Different Shipment Statuses</span>
              <strong>{statusOptions.length}</strong>
            </div>

            <div className="reports-info-row">
              <span>Export Format</span>
              <strong>CSV / Excel Compatible</strong>
            </div>

            <button
              className="reports-refresh-btn"
              onClick={loadReports}
              disabled={loading}
            >
              â†» Refresh Report Data
            </button>
          </div>
        </>
      )}
    </div>
  );
}


