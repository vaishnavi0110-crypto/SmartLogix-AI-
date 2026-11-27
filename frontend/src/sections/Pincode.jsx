
import { useState } from "react";
import { lookupPincode } from "../api";
import "./Pincode.css";
import { MapPin} from "lucide-react";

export default function Pincode() {
  const [pincode, setPincode] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSearch = async (e) => {
    e.preventDefault();
    setResult(null);
    setError("");

    if (!/^\d{6}$/.test(pincode.trim())) {
      setError("Please enter a valid 6-digit Indian PIN code.");
      return;
    }

    setLoading(true);

    try {
      const data = await lookupPincode(pincode.trim());
      setResult(data);
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to find this PIN code."
      );
    } finally {
      setLoading(false);
    }
  };

  const offices = (result?.post_offices || result?.PostOffice || []).slice(0, 1);

  return (
    <div className="pincode-page">
      <div className="pincode-header">
        <div>
          <h2>India Pincode Lookup</h2>
          <p>Find postal office, district, state and delivery location details.</p>
        </div>
        <div className="pincode-icon"><MapPin size={22} /></div>
      </div>

      <div className="pincode-search-card">
        <h3>Search Postal Code</h3>
        <p>Enter a 6-digit Indian PIN code to find its postal details.</p>

        <form className="pincode-search-form" onSubmit={handleSearch}>
          <input
            type="text"
            inputMode="numeric"
            maxLength="6"
            value={pincode}
            onChange={(e) => setPincode(e.target.value.replace(/\D/g, ""))}
            placeholder="Example: 600001"
            aria-label="Six digit PIN code"
          />

          <button type="submit" disabled={loading}>
            {loading ? "Searching..." : "Search Pincode"}
          </button>
        </form>

        {error && <div className="pincode-error">{error}</div>}
      </div>

      {result && (
        <div className="pincode-result-card">
          <div className="pincode-result-heading">
            <div>
              <span>SEARCH RESULT</span>
              <h3>{pincode}</h3>
            </div>
            <span className="pincode-found-badge">Serviceable</span>
          </div>

          {offices.length > 0 ? (
            <div className="pincode-office-grid">
              {offices.map((office, index) => (
                <div
                  className="pincode-office-card"
                  key={`${office.Name || office.name || "office"}-${index}`}
                >
                  <h4>{office.Name || office.name || "Postal Office"}</h4>

                  <div className="pincode-detail-row">
                    <span>District</span>
                    <strong>{office.District || office.district || "-"}</strong>
                  </div>

                  <div className="pincode-detail-row">
                    <span>State</span>
                    <strong>{office.State || office.state || "-"}</strong>
                  </div>

                  <div className="pincode-detail-row">
                    <span>Division</span>
                    <strong>{office.Division || office.division || "-"}</strong>
                  </div>

                  <div className="pincode-detail-row">
                    <span>Region</span>
                    <strong>{office.Region || office.region || "-"}</strong>
                  </div>

                  <div className="pincode-detail-row">
                    <span>Office Type</span>
                    <strong>{office.BranchType || office.branch_type || "-"}</strong>
                  </div>

                  </div>
              ))}
            </div>
          ) : (
            <div className="pincode-no-result">
              {result.Message || result.message || "No postal office details found."}
            </div>
          )}
        </div>
      )}

      <div className="pincode-info-card">
        <span>ℹ️</span>
        <div>
          <strong>Shipping Operations</strong>
          <p>
            Use this lookup to verify origin and destination PIN codes before
            creating a shipment booking.
          </p>
        </div>
      </div>
    </div>
  );
}
