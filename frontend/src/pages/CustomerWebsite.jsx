
import { useState } from "react";
import {
  Package, Search, Ship, Plane, Truck, Globe, ShieldCheck,
  ArrowRight, MapPin, Phone, Mail, Clock, CheckCircle,
  Boxes, Zap, Building2, Headphones, Route, RefreshCw,
  Menu, X, Anchor, MoveRight, Radio, Navigation, ChevronDown
} from "lucide-react";
import { publicTrackShipment } from "../api";
import "./CustomerWebsite.css";
import PublicAIChatbot from "../sections/PublicAIChatbot";

const formatTrackingDate = (value) => {
  if (!value) return "To be confirmed";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? String(value)
    : date.toLocaleDateString("en-IN");
};

export default function CustomerWebsite({ onLogin }) {
  const [bookingId, setBookingId] = useState("");
  const [trackingResult, setTrackingResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [loginDropdownOpen, setLoginDropdownOpen] = useState(false);

  const handleTrack = async (e) => {
    e.preventDefault();

    if (!bookingId.trim()) {
      setError("Please enter your Booking ID.");
      return;
    }

    setLoading(true);
    setError("");
    setTrackingResult(null);

    try {
      const result = await publicTrackShipment(bookingId.trim());
      setTrackingResult(result);
    } catch (err) {
      setError(
        err.response?.status === 404
          ? "Booking ID not found. Please check and try again."
          : "Unable to track shipment. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  const handleStaffLogin = (role) => {
    setLoginDropdownOpen(false);
    setMenuOpen(false);

    if (onLogin) onLogin(role);
  };

  const closeMenu = () => {
    setMenuOpen(false);
    setLoginDropdownOpen(false);
  };

  const roles = [
    { label: "Admin", value: "admin" },
    { label: "Accounts", value: "accounts" },
    { label: "CRM", value: "crm" },
    { label: "Operations", value: "operations" }
  ];

  const services = [
    { icon: <Truck />, number: "01", title: "Surface Cargo", description: "Dependable road transportation for domestic shipments across India." },
    { icon: <Plane />, number: "02", title: "Air Cargo", description: "Fast air freight solutions for urgent and time-sensitive deliveries." },
    { icon: <Ship />, number: "03", title: "Ocean Freight", description: "Reliable international cargo movement through global shipping routes." },
    { icon: <Zap />, number: "04", title: "Express Delivery", description: "Quick parcel and priority delivery for time-critical shipments." },
    { icon: <Boxes />, number: "05", title: "FTL / PTL / LTL", description: "Flexible full truckload and part-load transportation solutions." },
    { icon: <MapPin />, number: "06", title: "Door-to-Door", description: "Convenient pickup and delivery from your doorstep to destination." },
    { icon: <Building2 />, number: "07", title: "B2B / B2C Logistics", description: "Scalable logistics support for businesses and individual customers." },
    { icon: <RefreshCw />, number: "08", title: "Reverse Logistics", description: "Structured return shipment and reverse supply chain management." }
  ];

  const benefits = [
    { icon: <Globe />, title: "Wide Network", description: "Connected logistics operations across multiple destinations." },
    { icon: <ShieldCheck />, title: "Secure Handling", description: "A focus on safe and responsible shipment management." },
    { icon: <Clock />, title: "On-Time Focus", description: "Shipment visibility to help monitor delivery progress." },
    { icon: <Headphones />, title: "Customer Support", description: "Support-focused service for your shipping requirements." },
    { icon: <Route />, title: "Smart Technology", description: "Digital booking, shipment tracking and logistics management." },
    { icon: <CheckCircle />, title: "Reliable Service", description: "Practical shipping solutions designed around your needs." }
  ];

  const networkModes = [
    { icon: <Ship />, number: "01", title: "Ocean Freight", description: "International cargo movement through sea routes and port connections.", tag: "SEA CONNECTIVITY" },
    { icon: <Plane />, number: "02", title: "Air Freight", description: "Time-sensitive cargo movement through air transport connections.", tag: "AIR CONNECTIVITY" },
    { icon: <Truck />, number: "03", title: "Land Transport", description: "Domestic and regional cargo movement through road networks.", tag: "LAND CONNECTIVITY" }
  ];

  const trackingFields = [
    ["ORIGIN", trackingResult?.origin],
    ["DESTINATION", trackingResult?.destination],
    ["SHIPPING TYPE", trackingResult?.shipping_type],
    ["CONTAINER TYPE", trackingResult?.container_type],
    ["BOOKING DATE", formatTrackingDate(trackingResult?.booking_date)],
    ["EXPECTED DELIVERY", formatTrackingDate(trackingResult?.expected_delivery)]
  ];

  return (
    <div className="customer-website">
      <div className="customer-topbar">
        <div className="customer-topbar-inner">
          <span><Mail size={14} /> Logistics support and shipment assistance</span>
          <span><Clock size={14} /> Digital tracking access</span>
        </div>
      </div>

      <header className="customer-header">
        <a href="#home" className="customer-brand" onClick={closeMenu}>
          <span className="customer-brand-icon"><Ship size={27} /></span>
          <span className="customer-brand-text">
            SMARTLOGIX<span>AI</span>
            <small>GLOBAL LOGISTICS</small>
          </span>
        </a>

        <button
          className="customer-mobile-menu"
          onClick={() => setMenuOpen(!menuOpen)}
          aria-label="Toggle navigation"
        >
          {menuOpen ? <X /> : <Menu />}
        </button>

        <nav className={`customer-nav ${menuOpen ? "customer-nav-open" : ""}`}>
          <a href="#home" onClick={closeMenu}>Home</a>
          <a href="#about" onClick={closeMenu}>About</a>
          <a href="#services" onClick={closeMenu}>Services</a>
          <a href="#tracking" onClick={closeMenu}>Track Shipment</a>
          <a href="#network" onClick={closeMenu}>Global Network</a>
          <a href="#contact" onClick={closeMenu}>Contact</a>
        </nav>

        <div
          className="customer-login-dropdown"
          style={{ position: "relative" }}
        >
          <button
            type="button"
            className="customer-login-btn"
            onClick={() => setLoginDropdownOpen((previous) => !previous)}
            aria-expanded={loginDropdownOpen}
            aria-haspopup="true"
          >
            <ShieldCheck size={16} />
            Login
            <ChevronDown
              size={15}
              style={{
                transform: loginDropdownOpen ? "rotate(180deg)" : "rotate(0deg)",
                transition: "transform 0.2s ease"
              }}
            />
          </button>

          {loginDropdownOpen && (
            <div
              role="menu"
              style={{
                position: "absolute",
                top: "calc(100% + 10px)",
                right: 0,
                width: "190px",
                background: "#ffffff",
                border: "1px solid #e2e8f0",
                borderRadius: "12px",
                padding: "7px",
                boxShadow: "0 12px 30px rgba(15, 23, 42, 0.16)",
                zIndex: 10000
              }}
            >
              {roles.map((role) => (
                <button
                  key={role.value}
                  type="button"
                  role="menuitem"
                  onClick={() => handleStaffLogin(role.value)}
                  style={{
                    display: "block",
                    width: "100%",
                    padding: "12px 14px",
                    border: "none",
                    borderRadius: "8px",
                    background: "#ffffff",
                    color: "#1e293b",
                    textAlign: "left",
                    fontSize: "14px",
                    fontWeight: 600,
                    cursor: "pointer"
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.background = "#eff6ff";
                    e.currentTarget.style.color = "#1677D2";
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.background = "#ffffff";
                    e.currentTarget.style.color = "#1e293b";
                  }}
                >
                  {role.label}
                </button>
              ))}
            </div>
          )}
        </div>
      </header>

      <main>
        <section className="customer-hero" id="home">
          <div className="customer-hero-grid">
            <div className="customer-hero-content">
              <span className="customer-eyebrow customer-hero-eyebrow">
                <span className="customer-live-dot" />
                GLOBAL SHIPPING & LOGISTICS PLATFORM
              </span>

              <h1>
                Moving Cargo.
                <span>Connecting Possibilities.</span>
              </h1>

              <p>
                Your logistics journey, simplified. Discover intelligent
                shipping solutions, transparent shipment tracking and
                connected transportation services with SMARTLOGIX.
              </p>

              <div className="customer-hero-actions">
                <a href="#tracking" className="customer-primary-btn">
                  Track Your Shipment <ArrowRight size={18} />
                </a>
                <a href="#services" className="customer-secondary-btn">
                  Explore Our Services <MoveRight size={17} />
                </a>
              </div>

              <div className="customer-trust-points">
                <span><CheckCircle size={16} /> Smart Logistics</span>
                <span><CheckCircle size={16} /> Shipment Visibility</span>
                <span><CheckCircle size={16} /> Customer Focus</span>
              </div>
            </div>

            <div className="customer-hero-visual">
              <div className="customer-hero-image">
                <div className="customer-image-overlay" />
                <div className="customer-hero-image-label">
                  <span><Anchor size={15} /> CONNECTING GLOBAL TRADE</span>
                  <strong>Logistics without boundaries.</strong>
                </div>
                <div className="customer-floating-stat">
                  <span className="customer-floating-stat-icon"><Radio size={20} /></span>
                  <span>
                    <strong>Live Shipment Visibility</strong>
                    <small>Track your cargo progress</small>
                  </span>
                </div>
              </div>
              <div className="customer-hero-side-note">
                <span className="customer-live-dot" />
                SMART LOGISTICS. CONNECTED WORLD.
              </div>
            </div>
          </div>
          <div className="customer-hero-bottom-line" />
        </section>

        <section className="customer-tracking-section" id="tracking">
          <div className="customer-tracking-layout">
            <div className="customer-tracking-intro">
              <span className="customer-eyebrow">SHIPMENT VISIBILITY</span>
              <h2>Track your shipment.<br /><span>Stay in control.</span></h2>
              <p>
                Get shipment updates with your Booking ID. Check your
                shipment progress quickly and securely, without signing in.
              </p>
              <div className="customer-tracking-points">
                <span><ShieldCheck size={17} /> No login required</span>
                <span><Clock size={17} /> Convenient online access</span>
              </div>
            </div>

            <div className="customer-tracking-card">
              <div className="customer-tracking-card-heading">
                <div className="customer-tracking-icon"><Package size={25} /></div>
                <div>
                  <span>PUBLIC TRACKING PORTAL</span>
                  <h3>Where is your shipment?</h3>
                </div>
              </div>

              <p>Enter the Booking ID received after booking confirmation.</p>

              <form onSubmit={handleTrack}>
                <label htmlFor="public-booking-id">BOOKING ID</label>
                <div className="customer-tracking-input-row">
                  <div className="customer-input-wrap">
                    <Search size={18} />
                    <input
                      id="public-booking-id"
                      type="text"
                      placeholder="e.g. SLX-20261118-0001"
                      value={bookingId}
                      onChange={(e) => setBookingId(e.target.value)}
                      required
                    />
                  </div>
                  <button type="submit" disabled={loading}>
                    {loading ? "Checking..." : "Track Shipment"}
                    {!loading && <ArrowRight size={17} />}
                  </button>
                </div>
              </form>

              {error && <div className="customer-tracking-error">{error}</div>}

              {trackingResult && (
                <div className="customer-tracking-result">
                  <div className="customer-result-heading">
                    <div>
                      <span>TRACKING DETAILS</span>
                      <h3>Shipment Tracking Result</h3>
                    </div>
                    <span className="customer-result-badge">
                      <CheckCircle size={14} /> Found
                    </span>
                  </div>

                  <div className="customer-result-booking">
                    <span>BOOKING ID</span>
                    <strong>
                      {trackingResult.booking_id || trackingResult.order_id || bookingId}
                    </strong>
                  </div>

                  <div className="customer-result-status-card">
                    <span>SHIPMENT STATUS</span>
                    <strong>{trackingResult.shipment_status || "Status unavailable"}</strong>
                  </div>

                  <div className="customer-tracking-details">
                    {trackingFields.map(([label, value]) => (
                      <div key={label}>
                        <span>{label}</span>
                        <strong>{value ?? "â€”"}</strong>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="customer-tracking-secure">
                <ShieldCheck size={16} />
                Public tracking shows shipment progress without requiring login.
              </div>
            </div>
          </div>
        </section>

        <section className="customer-stats">
          <div><strong>Pan India</strong><span>Service Focus</span></div>
          <div><strong>Multi-Modal</strong><span>Transport Solutions</span></div>
          <div><strong>24 / 7</strong><span>Digital Tracking Access</span></div>
          <div><strong>Smart</strong><span>Logistics Management</span></div>
        </section>

        <section className="customer-about" id="about">
          <div className="customer-about-grid">
            <div className="customer-about-visual">
              <div className="customer-about-visual-top">
                <span>CONNECTED LOGISTICS</span>
                <Globe size={62} />
              </div>
              <div className="customer-about-visual-bottom">
                <span>SMARTLOGIX</span>
                <strong>One Platform.<br />Multiple Possibilities.</strong>
                <small>Integrated shipping and logistics intelligence</small>
              </div>
            </div>

            <div className="customer-about-content">
              <span className="customer-eyebrow">ABOUT SMARTLOGIX</span>
              <h2>Logistics That Move Your Business Forward</h2>
              <p>
                SMARTLOGIX is a digital shipping and logistics management
                platform designed to bring shipment booking, transportation
                services and delivery visibility together.
              </p>
              <p>
                From booking a shipment to checking its delivery status,
                our platform aims to make logistics operations simpler,
                more transparent and easier to manage.
              </p>
              <a href="#services" className="customer-text-link">
                Discover our services <ArrowRight size={17} />
              </a>
            </div>
          </div>
        </section>

        <section className="customer-services" id="services">
          <div className="customer-section-heading">
            <span className="customer-eyebrow">OUR PRODUCTS & SERVICES</span>
            <h2>Complete Shipping Solutions</h2>
            <p>
              Flexible transportation and logistics services for businesses,
              enterprises and individual shipping requirements.
            </p>
          </div>

          <div className="customer-services-grid">
            {services.map((service) => (
              <article className="customer-service-card" key={service.title}>
                <div className="customer-service-top">
                  <div className="customer-service-icon">{service.icon}</div>
                  <span>{service.number}</span>
                </div>
                <h3>{service.title}</h3>
                <p>{service.description}</p>
                <a href="#contact">Know More <ArrowRight size={15} /></a>
              </article>
            ))}
          </div>
        </section>

        <section className="customer-network" id="network">
          <div className="customer-network-inner">
            <div className="customer-network-heading">
              <span className="customer-eyebrow">GLOBAL NETWORK</span>
              <h2>Connected Shipping Solutions</h2>
              <p>
                Bringing ocean, air and land transportation together through
                connected logistics services and shipment visibility.
              </p>
            </div>

            <div className="customer-network-visual">
              <div className="customer-network-glow" />
              <div className="customer-network-orbit customer-network-orbit-one" />
              <div className="customer-network-orbit customer-network-orbit-two" />
              <div className="customer-network-center">
                <Globe size={74} strokeWidth={1.15} />
                <strong>SMARTLOGIX</strong>
                <span>CONNECTED WORLD</span>
              </div>
              <div className="customer-network-node customer-network-node-top">
                <span><Plane size={20} /></span>
                <small>AIR ROUTES</small>
              </div>
              <div className="customer-network-node customer-network-node-left">
                <span><Ship size={20} /></span>
                <small>OCEAN ROUTES</small>
              </div>
              <div className="customer-network-node customer-network-node-right">
                <span><Truck size={20} /></span>
                <small>LAND ROUTES</small>
              </div>
              <div className="customer-network-pin customer-network-pin-one"><MapPin size={17} /></div>
              <div className="customer-network-pin customer-network-pin-two"><Navigation size={16} /></div>
              <div className="customer-network-caption">
                <span className="customer-live-dot" />
                MULTI-MODAL LOGISTICS CONNECTIVITY
              </div>
            </div>

            <div className="customer-network-modes">
              {networkModes.map((mode) => (
                <article className="customer-network-mode-card" key={mode.title}>
                  <div className="customer-network-mode-top">
                    <span className="customer-network-mode-icon">{mode.icon}</span>
                    <span className="customer-network-mode-number">{mode.number}</span>
                  </div>
                  <small>{mode.tag}</small>
                  <h3>{mode.title}</h3>
                  <p>{mode.description}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="customer-tools" id="tools">
          <div className="customer-tools-heading">
            <span className="customer-eyebrow">SMART SHIPPING TOOLS</span>
            <h2>Your Shipping Journey Starts Here</h2>
            <p>Digital access for shipment tracking and authorized staff operations.</p>
          </div>

          <a href="#tracking" className="customer-tool-card">
            <span className="customer-tool-icon"><Search size={25} /></span>
            <span>
              <strong>Shipment Tracking</strong>
              <small>Check shipment status using your Booking ID.</small>
            </span>
            <ArrowRight />
          </a>

          <button
            className="customer-tool-card"
            onClick={() => handleStaffLogin(null)}
          >
            <span className="customer-tool-icon"><ShieldCheck size={25} /></span>
            <span>
              <strong>Staff Workspace</strong>
              <small>Secure login for authorized staff members.</small>
            </span>
            <ArrowRight />
          </button>
        </section>

        <section className="customer-benefits" id="benefits">
          <div className="customer-section-heading">
            <span className="customer-eyebrow">WHY SMARTLOGIX</span>
            <h2>Built Around Your Logistics Needs</h2>
            <p>
              A technology-driven approach to shipping, visibility and
              logistics coordination.
            </p>
          </div>

          <div className="customer-benefits-grid">
            {benefits.map((benefit) => (
              <div className="customer-benefit-card" key={benefit.title}>
                <div className="customer-benefit-icon">{benefit.icon}</div>
                <h3>{benefit.title}</h3>
                <p>{benefit.description}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="customer-cta">
          <div>
            <span className="customer-eyebrow">LET'S GET MOVING</span>
            <h2>Ready to Simplify Your Shipping?</h2>
            <p>Connect with SMARTLOGIX and explore smarter logistics management.</p>
          </div>
          <a href="#tracking" className="customer-cta-track">
            Track a Shipment <ArrowRight size={17} />
          </a>
        </section>

        <section className="customer-contact" id="contact">
          <div className="customer-contact-intro">
            <span className="customer-eyebrow">CONTACT & SUPPORT</span>
            <h2>Let's Move Your Business Forward</h2>
            <p>
              Need assistance with your shipping requirements?
              Connect with our logistics platform.
            </p>
          </div>

          <div className="customer-contact-items">
            <div><Phone size={20} /><span><strong>Customer Assistance</strong><small>Shipping support</small></span></div>
            <div><Mail size={20} /><span><strong>Email Support</strong><small>Logistics enquiries</small></span></div>
            <div><MapPin size={20} /><span><strong>Service Network</strong><small>Domestic and global logistics</small></span></div>
            <div><Clock size={20} /><span><strong>Digital Access</strong><small>Online shipment tracking</small></span></div>
          </div>
        </section>
      </main>

      <footer className="customer-footer">
        <div className="customer-footer-main">
          <div className="customer-footer-brand">
            <span className="customer-footer-logo"><Ship size={25} /></span>
            <span><strong>SMARTLOGIX</strong><small>GLOBAL SHIPPING & LOGISTICS</small></span>
          </div>
          <p>Connecting the world, intelligently.</p>
          <div className="customer-footer-links">
            <a href="#home">Home</a>
            <a href="#about">About</a>
            <a href="#services">Services</a>
            <a href="#network">Global Network</a>
            <a href="#tracking">Track Shipment</a>
            <a href="#contact">Contact</a>
          </div>
        </div>
        <div className="customer-footer-bottom">
          <span>Â© 2026 SMARTLOGIX. All rights reserved.</span>
          <span>Smart Shipping. Connected World.</span>
        </div>
      </footer>

      <PublicAIChatbot />
    </div>
  );
}


