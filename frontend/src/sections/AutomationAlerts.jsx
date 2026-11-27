
import { useEffect, useState } from "react";
import { getAutomationAlerts } from "../api";

export default function AutomationAlerts() {
  const [data, setData] = useState({
    total_alerts: 0,
    alerts: [],
  });

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadAlerts = async () => {
    try {
      setError("");
      const result = await getAutomationAlerts();
      setData(result);
    } catch (err) {
      console.error("Automation alerts error:", err);
      setError(
        err.response?.data?.detail || "Unable to load automation alerts."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAlerts();

    const interval = window.setInterval(loadAlerts, 60000);

    return () => window.clearInterval(interval);
  }, []);

  return (
    <section
      className="panel"
      style={{
        padding: "12px",
        margin: 0,
        minWidth: 0,
        alignSelf: "stretch",
      }}
    >
      {/* HEADER */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "6px",
          marginBottom: "10px",
        }}
      >
        <div style={{ minWidth: 0 }}>
          <span
            className="eyebrow"
            style={{ fontSize: "9px" }}
          >
            SMARTLOGIX
          </span>

          <h3
            style={{
              fontSize: "15px",
              margin: "4px 0",
            }}
          >
            Notifications
          </h3>

          <p
            style={{
              fontSize: "10px",
              margin: 0,
              lineHeight: 1.4,
            }}
          >
            Shipment and document alerts
          </p>
        </div>

        <button
          type="button"
          onClick={loadAlerts}
          style={{
            padding: "6px 8px",
            fontSize: "10px",
            whiteSpace: "nowrap",
          }}
        >
          Refresh
        </button>
      </div>

      {/* TOTAL ALERTS */}
      <div
        style={{
          background: "#e8f5ed",
          borderRadius: "8px",
          padding: "9px 11px",
          marginBottom: "10px",
        }}
      >
        <span
          style={{
            fontSize: "10px",
            color: "#075b39",
          }}
        >
          Total Active Alerts
        </span>

        <h2
          style={{
            margin: "2px 0 0",
            color: "#075b39",
            fontSize: "22px",
          }}
        >
          {data.total_alerts}
        </h2>
      </div>

      {/* ALERT CONTENT */}
      {loading ? (
        <p style={{ fontSize: "11px" }}>
          Loading alerts...
        </p>
      ) : error ? (
        <p style={{ color: "#dc2626", fontSize: "11px" }}>
          {error}
        </p>
      ) : data.alerts.length === 0 ? (
        <p style={{ fontSize: "11px" }}>
          No active alerts. All clear!
        </p>
      ) : (
        <div
          style={{
            display: "grid",
            gap: "7px",
            maxHeight: "220px",
            overflowY: "auto",
          }}
        >
          {data.alerts.map((alert, index) => (
            <div
              key={`${alert.order_id}-${index}`}
              style={{
                padding: "8px",
                border: "1px solid #e5e7eb",
                borderLeft: "3px solid #dc2626",
                borderRadius: "7px",
                background: "#fff",
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: "5px",
                  flexWrap: "wrap",
                }}
              >
                <strong style={{ fontSize: "11px" }}>
                  {alert.type}
                </strong>

                <span
                  style={{
                    color: "#dc2626",
                    fontSize: "9px",
                    fontWeight: 700,
                  }}
                >
                  {alert.priority}
                </span>
              </div>

              <p
                style={{
                  fontSize: "10px",
                  margin: "5px 0 2px",
                }}
              >
                <strong>Order:</strong> {alert.order_id}
              </p>

              <p
                style={{
                  fontSize: "10px",
                  margin: "2px 0",
                }}
              >
                <strong>Customer:</strong> {alert.customer}
              </p>

              <p
                style={{
                  fontSize: "10px",
                  lineHeight: 1.4,
                  margin: "5px 0 0",
                  color: "#64748b",
                }}
              >
                {alert.message}
              </p>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}


