
import { useState, useEffect } from "react";
import {
  Search,
  Ship,
  Clock,
  MapPin,
  Package,
  Weight,
  CreditCard,
  CheckCircle2,
  Truck,
} from "lucide-react";
import toast from "react-hot-toast";
import { calculateShippingQuote } from "../api";

const materialTypes = [
  "General Goods",
  "Electronics",
  "Clothing & Textiles",
  "Food & Perishables",
  "Fragile Items",
  "Machinery",
  "Chemicals",
  "Pharmaceuticals",
  "Furniture",
  "Automotive Parts",
];

const initialForm = {
  origin_pincode: "",
  destination_pincode: "",
  material_type: "General Goods",
  service_type: "Air",
  weight_kg: "",
  no_of_boxes: "1",
  payment_mode: "Cash",
};

function usePincodeLocation(pincode) {
  const [location, setLocation] = useState("");
  const [status, setStatus] = useState("");

  useEffect(() => {
    setLocation("");
    setStatus("");

    if (!/^\d{6}$/.test(pincode)) return;

    const controller = new AbortController();

    const timer = setTimeout(async () => {
      setStatus("loading");

      try {
        const response = await fetch(
          `https://api.postalpincode.in/pincode/${pincode}`,
          { signal: controller.signal }
        );

        const data = await response.json();
        const offices = data?.[0]?.PostOffice;

        if (data?.[0]?.Status === "Success" && offices?.length) {
          const office = offices[0];
          setLocation(`${office.District}, ${office.State}`);
          setStatus("success");
        } else {
          setStatus("invalid");
        }
      } catch (error) {
        if (error.name !== "AbortError") {
          setStatus("error");
        }
      }
    }, 400);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [pincode]);

  return { location, status };
}

export default function RateSearch() {
  const [form, setForm] = useState(initialForm);
  const [rates, setRates] = useState([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);

  const originLocation = usePincodeLocation(form.origin_pincode);
  const destinationLocation = usePincodeLocation(
    form.destination_pincode
  );

  const handleChange = (e) => {
    const { name, value } = e.target;

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }));
  };

  const handleSearch = async (e) => {
    e.preventDefault();

    if (!/^\d{6}$/.test(form.origin_pincode)) {
      toast.error("Enter a valid 6-digit Origin Pincode");
      return;
    }

    if (!/^\d{6}$/.test(form.destination_pincode)) {
      toast.error("Enter a valid 6-digit Destination Pincode");
      return;
    }

    if (form.origin_pincode === form.destination_pincode) {
      toast.error("Origin and destination pincodes cannot be the same");
      return;
    }

    if (!form.weight_kg || Number(form.weight_kg) <= 0) {
      toast.error("Enter a valid shipment weight");
      return;
    }

    if (!form.no_of_boxes || Number(form.no_of_boxes) < 1) {
      toast.error("Enter at least one box");
      return;
    }

    setLoading(true);
    setSearched(false);
    setRates([]);

    try {
      const payload = {
        ...form,
        weight_kg: Number(form.weight_kg),
        no_of_boxes: Number(form.no_of_boxes),
      };

      const data = await calculateShippingQuote(payload);

      if (data.message) {
        toast.error(data.message);
        return;
      }

      const results = data.results || [];
      setRates(results);
      setSearched(true);

      if (results.length) {
        toast.success("Freight estimate calculated successfully!");
      } else {
        toast.error("Unable to calculate freight estimate");
      }
    } catch (error) {
      toast.error(
        error.response?.data?.detail ||
          "Unable to calculate shipping rate"
      );
    } finally {
      setLoading(false);
    }
  };

  const handleReset = () => {
    setForm(initialForm);
    setRates([]);
    setSearched(false);
  };

  return (
    <div className="rate-search-page">

      {/* PAGE HEADING */}
      <div className="rate-page-heading">
        <span className="rate-eyebrow">
          SMARTLOGIX / RATE MANAGEMENT
        </span>

        <h1>Shipping Rate Search</h1>

        <p>
          Calculate estimated freight charges based on your shipment
          requirements and preferred delivery service.
        </p>
      </div>

      {/* RATE SEARCH FORM */}
      <div className="rate-search-card">

        <div className="rate-card-icon">
          <Ship size={25} />
        </div>

        <span className="rate-card-label">
          GLOBAL FREIGHT SERVICES
        </span>

        <h2>Find Your Shipping Rate</h2>

        <p className="rate-card-description">
          Enter your shipment details to calculate an estimated freight quote.
        </p>

        <form onSubmit={handleSearch}>

          <div className="rate-form-grid">

            {/* ROW 1 - FOUR FIELDS */}

            <div className="rate-field">
              <label>
                <MapPin size={15} />
                Origin Pincode <span>*</span>
              </label>

              <input
                type="text"
                name="origin_pincode"
                placeholder="Origin Pincode"
                value={form.origin_pincode}
                onChange={handleChange}
                maxLength={6}
                inputMode="numeric"
                pattern="[0-9]{6}"
                required
              />

              {originLocation.status === "loading" && (
                <small className="rate-location-loading">
                  Finding location...
                </small>
              )}

              {originLocation.status === "success" && (
                <small className="rate-location-success">
                  <MapPin size={13} />
                  {originLocation.location}
                </small>
              )}

              {originLocation.status === "invalid" && (
                <small className="rate-location-error">
                  Invalid Pincode
                </small>
              )}
            </div>

            <div className="rate-field">
              <label>
                <MapPin size={15} />
                Destination Pincode <span>*</span>
              </label>

              <input
                type="text"
                name="destination_pincode"
                placeholder="Destination Pincode"
                value={form.destination_pincode}
                onChange={handleChange}
                maxLength={6}
                inputMode="numeric"
                pattern="[0-9]{6}"
                required
              />

              {destinationLocation.status === "loading" && (
                <small className="rate-location-loading">
                  Finding location...
                </small>
              )}

              {destinationLocation.status === "success" && (
                <small className="rate-location-success">
                  <MapPin size={13} />
                  {destinationLocation.location}
                </small>
              )}

              {destinationLocation.status === "invalid" && (
                <small className="rate-location-error">
                  Invalid Pincode
                </small>
              )}
            </div>

            <div className="rate-field">
              <label>
                <Package size={15} />
                Material Type <span>*</span>
              </label>

              <select
                name="material_type"
                value={form.material_type}
                onChange={handleChange}
                required
              >
                {materialTypes.map((material) => (
                  <option key={material} value={material}>
                    {material}
                  </option>
                ))}
              </select>
            </div>

            <div className="rate-field">
              <label>
                <Truck size={15} />
                Service Type <span>*</span>
              </label>

              <select
                name="service_type"
                value={form.service_type}
                onChange={handleChange}
                required
              >
                <option value="Air">Air</option>
                <option value="Road">Road</option>
                <option value="Train">Train</option>
              </select>
            </div>

            {/* ROW 2 - THREE FIELDS */}

            <div className="rate-field">
              <label>
                <Weight size={15} />
                Weight (KG) <span>*</span>
              </label>

              <input
                type="number"
                name="weight_kg"
                placeholder="Shipment Weight"
                value={form.weight_kg}
                onChange={handleChange}
                min="0.1"
                step="0.1"
                required
              />
            </div>

            <div className="rate-field">
              <label>
                <Package size={15} />
                No. of Boxes <span>*</span>
              </label>

              <input
                type="number"
                name="no_of_boxes"
                placeholder="Number of Boxes"
                value={form.no_of_boxes}
                onChange={handleChange}
                min="1"
                step="1"
                required
              />
            </div>

            <div className="rate-field">
              <label>
                <CreditCard size={15} />
                Mode of Payment <span>*</span>
              </label>

              <select
                name="payment_mode"
                value={form.payment_mode}
                onChange={handleChange}
                required
              >
                <option value="Cash">Cash</option>
                <option value="ToPay">ToPay</option>
                <option value="Credit">Credit</option>
              </select>
            </div>

          </div>

          {/* FORM BUTTONS */}
          <div className="rate-form-actions">

            <button
              type="button"
              className="rate-reset-button"
              onClick={handleReset}
              disabled={loading}
            >
              Reset
            </button>

            <button
              type="submit"
              className="rate-search-button"
              disabled={loading}
            >
              <Search size={17} />
              {loading
                ? "Calculating Rate..."
                : "Calculate Shipping Rate"}
            </button>

          </div>

        </form>

        <div className="rate-search-note">
          <CheckCircle2 size={14} />
          Simulated freight estimate Â· Not a live carrier quote
        </div>

      </div>

      {/* QUOTE RESULTS */}
      {searched && (
        <div className="rate-results">

          <div className="rate-results-heading">
            <div>
              <span className="rate-eyebrow">QUOTE RESULTS</span>
              <h2>Your Estimated Shipping Rate</h2>
              <p>Based on the shipment details you provided.</p>
            </div>

            <span className="rate-results-count">
              {rates.length} Quote Found
            </span>
          </div>

          {rates.map((rate) => (
            <div className="rate-result-card" key={rate.id}>

              <div className="rate-result-top">
                <span className="rate-provider-label">
                  SMARTLOGIX FREIGHT ESTIMATE
                </span>

                <span className="rate-active">
                  <i />
                  Calculated
                </span>
              </div>

              <div className="rate-result-route">
                <div>
                  <small>ORIGIN PINCODE</small>
                  <strong>{rate.origin}</strong>
                </div>

                <div className="rate-route-icon">
                  <Ship size={20} />
                </div>

                <div>
                  <small>DESTINATION PINCODE</small>
                  <strong>{rate.destination}</strong>
                </div>
              </div>

              <div className="rate-price-section">
                <small>ESTIMATED FREIGHT PRICE</small>

                <h2>
                  â‚¹{Number(rate.freight_price).toLocaleString("en-IN")}
                </h2>
              </div>

              <div className="rate-result-details">

                <div>
                  <Package size={15} />
                  <span>{rate.container_type}</span>
                </div>

                <div>
                  <Truck size={15} />
                  <span>{rate.shipping_type}</span>
                </div>

                <div>
                  <Weight size={15} />
                  <span>{rate.weight_kg} KG</span>
                </div>

                <div>
                  <Clock size={15} />
                  <span>{rate.transit_days} days</span>
                </div>

                <div>
                  <CreditCard size={15} />
                  <span>{rate.payment_mode}</span>
                </div>

              </div>

              <div className="rate-demo-disclaimer">
                Simulated Demo Estimate Â· Final charges may vary
              </div>

            </div>
          ))}

        </div>
      )}

    </div>
  );
}


