
import { useEffect, useState } from "react";

import AIChatbot from "./sections/AIChatbot";
import VolumetricCalculator from "./sections/VolumetricCalculator";
import NewEntry from "./sections/NewEntry";
import Pincode from "./sections/Pincode";
import POD from "./sections/POD";
import Reports from "./sections/Reports";
import RateSearch from "./sections/RateSearch";
import Tracking from "./sections/Tracking";
import CustomerWebsite from "./pages/CustomerWebsite";
import EwayBillManagement from "./sections/EwayBillManagement";
import FinanceManagement from "./sections/FinanceManagement";
import AutomationAlerts from "./sections/AutomationAlerts";


import {
  getOrders,
  getSummary,
  updateShipmentStatus,
  deleteShipment,
  loginUser,
  getMyAccount,
  createStaffAccount,
  getAccessToken,
  logoutUser,
  getCrmClients,
  getCrmCustomerBookings,
  updateCrmCustomer,
  getEwayBills,
  getFinanceSummary,
  getInvoices,
  createInvoice,
  recordPayment,
} from "./api";

import {
  LayoutDashboard,
  Ship,
  Package,
  Users,
  BarChart3,
  Search,
  ArrowUpRight,
  Anchor,
  Globe,
  RefreshCw,
  PlusCircle,
  MapPin,
  ShieldCheck,
  CreditCard,
  FileText,
  Headset,
  Truck,
  ChevronRight,
  LogOut,
  ChevronDown,
  FilePlus,
  Calculator,
  ClipboardList,
  Pencil,
  Eye,
  X,
} from "lucide-react";

import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  Legend,
} from "recharts";

import "./App.css";

const ROLE_USERNAME_KEYS = {
  admin: "smartlogix_admin_username",
  accounts: "smartlogix_accounts_username",
  crm: "smartlogix_crm_username",
  operations: "smartlogix_operations_username",
};

const SHIPMENT_STATUSES = [
  "Booking Confirmed",
  "Dispatched",
  "In Transit",
  "Delivered",
  "Delayed",
];

const CHART_COLORS = [
  "#1677D2",
  "#2563EB",
  "#0EA5E9",
  "#1E40AF",
  "#60A5FA",
];

const formatINR = (value) =>
  `₹${Number(value || 0).toLocaleString("en-IN", {
    maximumFractionDigits: 0,
  })}`;

const bookingPages = [
  "New Entry",
  "Volumetric Calculation",
  "Booking List",
  "Rate Search",
];

const allowedPages = {
  admin: [
    "Dashboard", "New Entry", "Volumetric Calculation", "Booking List",
    "Rate Search", "Shipments", "Shipment Tracking", "Pincode", "POD",
    "E-Way Bill Management", "Clients", "Analytics", "Invoice & Payment",
    "Reports", "Staff Management",
  ],
 accounts: [
  "Accounts Dashboard",
  "Booking List",
  "E-Way Bill Management",
  "Reports",
  "Invoice & Payment"
],

 crm: [
  "New Entry",
  "Volumetric Calculation",
  "Booking List",
  "Rate Search",
  "Pincode",
  "Shipments",
  "Shipment Tracking",
  "POD",
  "Clients",
  "Reports",
],

operations: [
  "New Entry",
  "Volumetric Calculation",
  "Booking List",
  "Rate Search",
  "Pincode",
  "Shipments",
  "Shipment Tracking",
  "POD",
],
};

const navItems = [
  { name: "Dashboard", page: "Dashboard", icon: LayoutDashboard },
  { name: "Booking", page: "Booking", icon: PlusCircle },
  { name: "Shipments", page: "Shipments", icon: Ship },
  { name: "Tracking", page: "Shipment Tracking", icon: MapPin },
  { name: "Pincode", page: "Pincode", icon: Search },
  { name: "POD", page: "POD", icon: ClipboardList },
  { name: "E-Way Bill", page: "E-Way Bill Management", icon: FileText },
  { name: "Clients", page: "Clients", icon: Users },
  { name: "Staff Management", page: "Staff Management", icon: Users },
  { name: "Analytics", page: "Analytics", icon: BarChart3 },
  { name: "Invoice & Payment", page: "Invoice & Payment", icon: FileText },
  { name: "Reports", page: "Reports", icon: FileText },
];

const quickAccessItems = [
  {
    name: "Track Shipment",
    description: "Track your cargo",
    icon: MapPin,
    page: "Shipment Tracking",
  },
  {
    name: "Rate Search",
    description: "Compare freight rates",
    icon: Search,
    page: "Rate Search",
  },
  {
    name: "Book Shipment",
    description: "Create new booking",
    icon: PlusCircle,
    page: "New Entry",
  },
  {
    name: "Shipments",
    description: "Manage your orders",
    icon: Package,
    page: "Shipments",
  },
  {
    name: "E-Way Bill Management",
    description: "View E-Way Bill records",
    icon: FileText,
    page: "E-Way Bill Management",
  },
  {
    name: "Clients",
    description: "Client directory",
    icon: Users,
    page: "Clients",
  },
  {
    name: "Analytics",
    description: "Business insights",
    icon: BarChart3,
    page: "Analytics",
  },
];

function App() {
  const [selectedOrder, setSelectedOrder] = useState(null);
  const [orders, setOrders] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);

  const [crmClients, setCrmClients] = useState([]);
  const [crmBookings, setCrmBookings] = useState([]);
  const [selectedCustomer, setSelectedCustomer] = useState(null)
  const [clientModal, setCustomerModal] = useState("");
  const [clientName, setCustomerName] = useState("");
  const [clientEmail, setCustomerEmail] = useState("");
  const [clientSaving, setCustomerSaving] = useState(false);

  const [ewayBills, setEwayBills] = useState([]);
  const [financeSummary, setFinanceSummary] = useState(null);
  const [invoices, setInvoices] = useState([]);

  const [active, setActive] = useState("Dashboard");
  const [bookingMenuOpen, setBookingMenuOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [currentUser, setCurrentUser] = useState(null);
  const [selectedLoginRole, setSelectedLoginRole] = useState("");
  const [showLogin, setShowLogin] = useState(false);
  const [authChecking, setAuthChecking] = useState(true);

  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);
  const [loginSuccessMessage, setLoginSuccessMessage] = useState("");

  const [showLoadingScreen, setShowLoadingScreen] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [statusDrafts, setStatusDrafts] = useState({});
  const [message, setMessage] = useState("");
  const [savingOrder, setSavingOrder] = useState("");
  const [refreshing, setRefreshing] = useState(false);

const [staffUsername, setStaffUsername] = useState("");
const [staffFullName, setStaffFullName] = useState("");
const [staffEmail, setStaffEmail] = useState("");
const [staffPassword, setStaffPassword] = useState("");
const [staffMessage, setStaffMessage] = useState("");
const [staffSaving, setStaffSaving] = useState(false);

  const userRole = String(currentUser?.role || "").toLowerCase();

  const canAccess = (page, user = currentUser) => {
    const role = String(user?.role || "").toLowerCase();
    return (allowedPages[role] || []).includes(page);
  };

  const defaultPage = (role) => {
    const pages = {
  admin: "Dashboard",
  accounts: "Accounts Dashboard",
  crm: "Clients",
  operations: "Booking List", 
};

    return pages[String(role || "").toLowerCase()] || "Dashboard";
  };

  const normalizeArray = (data, keys = []) => {
    if (Array.isArray(data)) return data;

    for (const key of keys) {
      if (Array.isArray(data?.[key])) return data[key];
    }

    return [];
  };

  const loadData = async (silent = false, user = currentUser) => {
    try {
      if (silent) setRefreshing(true);
      else setLoading(true);

      const role = String(user?.role || "").toLowerCase();

      if (!role) {
        setOrders([]);
        setSummary(null);
        setCrmClients([]);
        setEwayBills([]);
        setFinanceSummary(null);
        setInvoices([]);
        return;
      }


if (role === "crm") {
  const [clientData, orderData] = await Promise.all([
    getCrmClients(),
    getOrders(),
  ]);

  setCrmClients(
    normalizeArray(clientData, ["clients", "data"])
  );

  setOrders(
    normalizeArray(orderData, ["orders", "data"])
  );

  setSummary(null);
  setEwayBills([]);
  setFinanceSummary(null);
  setInvoices([]);
}
else {
        const orderData = await getOrders();
        setOrders(normalizeArray(orderData, ["orders", "data"]));

        if (role === "admin" || role === "accounts") {
          const summaryData = await getSummary();
          setSummary(summaryData || null);

          try {
            const [financeSummaryData, invoiceData] = await Promise.all([
              getFinanceSummary(),
              getInvoices(),
            ]);
            setFinanceSummary(financeSummaryData || null);
            setInvoices(normalizeArray(invoiceData, ["invoices", "data"]));
          } catch (financeError) {
            console.error("Finance data loading error:", financeError);
            setFinanceSummary(null);
            setInvoices([]);
          }
        } else {
          setSummary(null);
          setFinanceSummary(null);
          setInvoices([]);
        }

        if (role === "accounts" || role === "admin") {
          try {
            const billData = await getEwayBills();
            setEwayBills(
              normalizeArray(billData, ["eway_bills", "data"])
            );
          } catch (error) {
            console.error("E-Way Bill loading error:", error);
            setEwayBills([]);
          }
        } else {
          setEwayBills([]);
        }

        setCrmClients([]);
      }

      setMessage("");
    } catch (error) {
      console.error("API connection error:", error);
      setMessage(
        error.response?.data?.detail ||
          "Unable to load permitted data. Please check backend permissions."
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    let isMounted = true;

    const restoreSession = async () => {
      const token = getAccessToken();

      if (!token) {
        if (isMounted) setAuthChecking(false);
        return;
      }

      try {
        const user = await getMyAccount();

        if (!isMounted) return;

        if (!allowedPages[String(user?.role || "").toLowerCase()]) {
          throw new Error("This account does not have an assigned platform role.");
        }

        setCurrentUser(user);
        setActive(defaultPage(user?.role));
        await loadData(false, user);
      } catch (error) {
        console.error("Session restore error:", error);
        logoutUser();

        if (isMounted) {
          setCurrentUser(null);
          setOrders([]);
          setSummary(null);
          setCrmClients([]);
          setEwayBills([]);
        }
      } finally {
        if (isMounted) setAuthChecking(false);
      }
    };

    restoreSession();

    return () => {
      isMounted = false;
    };
  }, []);

  useEffect(() => {
    if (!currentUser) {
      setShowLoadingScreen(false);
      return;
    }

    setShowLoadingScreen(true);

    const timer = window.setTimeout(
      () => setShowLoadingScreen(false),
      700
    );

    return () => window.clearTimeout(timer);
  }, [currentUser]);

  const navigateTo = (page) => {
    if (!canAccess(page)) return;

    setActive(page);
    setBookingMenuOpen(false);
    setMobileNavOpen(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleLogin = async (e) => {
  e.preventDefault();
  setLoginError("");
  setLoginLoading(true);

  try {
    await loginUser(loginUsername.trim(), loginPassword);

    const user = await getMyAccount();
    const role = String(user?.role || "").toLowerCase();

    if (role !== selectedLoginRole) {
  throw new Error(
    `This account is not authorized for ${selectedLoginRole} login.`
  );
}

    if (!allowedPages[role]) {
      throw new Error(
        "This account does not have an assigned platform role."
      );
    }

    try {
  localStorage.setItem(
    ROLE_USERNAME_KEYS[role],
    loginUsername.trim()
  );
} catch (storageError) {
  console.error("Username storage error:", storageError);
}

    const roleNames = {
  admin: "Admin",
  accounts: "Accounts",
  crm: "CRM",
  operations: "Operations",
};

    const roleName = roleNames[role] || "User";

    setLoginSuccessMessage(`${roleName} Login Successful!`);

    window.setTimeout(() => {
      setLoginSuccessMessage("");
    }, 1000);

    setShowLoadingScreen(true);
    setCurrentUser(user);
    setShowLogin(false);
    setLoginPassword("");
    setActive(defaultPage(role));

    await loadData(false, user);
  } catch (error) {
    console.error("Login error:", error);
    logoutUser();
    setCurrentUser(null);
    setLoginSuccessMessage("");

    setLoginError(
      error.response?.data?.detail ||
        error.message ||
        "Login failed. Please check your username and password."
    );
  } finally {
    setLoginLoading(false);
  }
};

  const openLogin = (role = "") => {
  let savedUsername = "";

  try {
    const usernameKey = ROLE_USERNAME_KEYS[role];

    savedUsername = usernameKey
      ? localStorage.getItem(usernameKey) || ""
      : "";
  } catch (error) {
    console.error("Username storage error:", error);
  }

  setSelectedLoginRole(role);
  setLoginUsername("");
setLoginPassword("");
  setLoginError("");
  setShowLogin(true);
};

  const handleLogout = () => {
    logoutUser();
    setCurrentUser(null);
    setSelectedLoginRole("");
    setLoginUsername("");
    setLoginPassword("");
    setLoginError("");
    setOrders([]);
    setSummary(null);
    setCrmClients([]);
    setCrmBookings([]);
    setEwayBills([]);
    setFinanceSummary(null);
    setInvoices([]);
    setSelectedCustomer(null);
    setCustomerModal("");
    setActive("Dashboard");
    setLoading(false);
    setBookingMenuOpen(false);
  };

  const handleCreateStaff = async (event) => {
  event.preventDefault();
  setStaffMessage("");

  if (staffPassword.length < 4) {
  setStaffMessage("Password must contain at least 4 characters.");
  return;
}

  try {
    setStaffSaving(true);

    const response = await createStaffAccount({
      username: staffUsername.trim(),
      full_name: staffFullName.trim(),
      email: staffEmail.trim() || null,
      password: staffPassword,
      role: "operations",
    });

    setStaffMessage(
      response.message || "Operations account created successfully!"
    );

    setStaffUsername("");
    setStaffFullName("");
    setStaffEmail("");
    setStaffPassword("");
  } catch (error) {
    setStaffMessage(
      error.response?.data?.detail || "Unable to create staff account."
    );
  } finally {
    setStaffSaving(false);
  }
};

  const handleStatusUpdate = async (orderId) => {
    if (userRole !== "admin") return;

    const order = orders.find((item) => item.order_id === orderId);
    const newStatus =
      statusDrafts[orderId] ?? order?.shipment_status;

    if (!newStatus || !order) return;

    try {
      setSavingOrder(orderId);
      setMessage("");

      await updateShipmentStatus(orderId, newStatus);

      setStatusDrafts((previous) => {
        const updated = { ...previous };
        delete updated[orderId];
        return updated;
      });

      setMessage(`${orderId} status updated successfully.`);
      await loadData(true);
    } catch (error) {
      console.error("Status update error:", error);
      setMessage("Status update failed. Please try again.");
    } finally {
      setSavingOrder("");
    }
  };

  const handleDelete = async (orderId) => {
    if (userRole !== "admin") return;

    const confirmed = window.confirm(
      `Are you sure you want to delete ${orderId}? This action cannot be undone.`
    );

    if (!confirmed) return;

    try {
      setMessage("");
      await deleteShipment(orderId);

      setStatusDrafts((previous) => {
        const updated = { ...previous };
        delete updated[orderId];
        return updated;
      });

      setMessage(`${orderId} deleted successfully.`);
      await loadData(true);
    } catch (error) {
      console.error("Delete shipment error:", error);
      setMessage("Shipment deletion failed. Please try again.");
    }
  };

  const openCustomerHistory = async (client) => {
    const email =
      client.client_email ||
      client.email ||
      "";

    if (!email) {
      setMessage("This client does not have an email address.");
      return;
    }

    try {
      setSelectedCustomer(client);
      setCustomerModal("history");
      setCrmBookings([]);
      setMessage("");

      const data = await getCrmCustomerBookings(email);
      setCrmBookings(
        normalizeArray(data, ["bookings", "orders", "data"])
      );
    } catch (error) {
      console.error("Customer booking history error:", error);
      setMessage(
        error.response?.data?.detail ||
          "Unable to load this client's booking history."
      );
    }
  };

  const openCustomerEdit = (client) => {
    setSelectedCustomer(client);
    setCustomerName(
      client.client_name || client.name || ""
    );
    setCustomerEmail(
      client.client_email || client.email || ""
    );
    setCustomerModal("edit");
    setMessage("");
  };

  const handleCustomerUpdate = async (e) => {
    e.preventDefault();

    if (userRole !== "crm" && userRole !== "admin") return;

    const originalEmail =
      selectedCustomer?.client_email ||
      selectedCustomer?.email;

    if (!originalEmail) {
      setMessage("Original client email is missing.");
      return;
    }

    if (!clientName.trim() || !clientEmail.trim()) {
      setMessage("Please enter client name and email.");
      return;
    }

    try {
      setCustomerSaving(true);
      setMessage("");

      await updateCrmCustomer(originalEmail, {
        client_name: clientName.trim(),
        new_email: clientEmail.trim(),
      });

      setCustomerModal("");
      setSelectedCustomer(null);
      setMessage("Customer details updated successfully.");

      await loadData(true);
    } catch (error) {
      console.error("Customer update error:", error);
      setMessage(
        error.response?.data?.detail ||
          "Customer update failed. Please try again."
      );
    } finally {
      setCustomerSaving(false);
    }
  };
  const filteredOrders = orders.filter((order) => {
    const searchValue = search.trim().toLowerCase();

    const searchableFields = [
      order.order_id,
      order.customer_name,
      order.client_name,
      order.customer_email,
      order.client_email,
      order.client_code,
      order.origin,
      order.destination,
    ];

    const matchesSearch = searchableFields.some((field) =>
      String(field || "").toLowerCase().includes(searchValue)
    );

    const orderStatus = String(
      order.shipment_status || order.status || ""
    )
      .trim()
      .toLowerCase()
      .replaceAll("_", " ");

    const selectedStatus = statusFilter.trim().toLowerCase();
    const matchesStatus =
      selectedStatus === "all" || orderStatus === selectedStatus;

    return matchesSearch && matchesStatus;
  });

  const statusData = [
    {
      name: "Delivered",
      value: Number(summary?.delivered_orders || 0),
    },
    {
      name: "In Transit",
      value: Number(summary?.in_transit_orders || 0),
    },
    {
      name: "Other",
      value: Math.max(
        0,
        Number(summary?.total_orders || 0) -
          Number(summary?.delivered_orders || 0) -
          Number(summary?.in_transit_orders || 0)
      ),
    },
  ];

  const revenueData = orders
    .slice()
    .reverse()
    .map((order) => ({
      name: order.order_id?.slice(-4) || "N/A",
      revenue: Number(order.freight_price || 0),
    }));

  const clientData = Object.values(
  orders.reduce((clients, order, index) => {
    const clientName = String(
      order.customer_name || order.client_name || ""
    )
      .trim()
      .replace(/\s+/g, " ");

    const clientEmail = String(
      order.customer_email || order.client_email || ""
    ).trim();

    const clientCode = String(order.client_code || "").trim();

    const key = clientCode
      ? `code-${clientCode.toLowerCase()}`
      : clientEmail
      ? `email-${clientEmail.toLowerCase()}`
      : clientName
      ? `name-${clientName.toLowerCase()}`
      : `shipment-${order.order_id || order.id || index}`;

    if (!clients[key]) {
      clients[key] = {
        key,
        name: clientName || "Unknown Client",
        email: clientEmail || "Email not added",
        clientCode: clientCode || "Not Available",
        totalShipments: 0,
        totalRevenue: 0,
        shipments: [],
      };
    }

    clients[key].totalShipments += 1;
    clients[key].totalRevenue += Number(order.freight_price || 0);
    clients[key].shipments.push(order);

    return clients;
  }, {})
);

const totalRevenue = orders.reduce(
  (total, order) => total + Number(order.freight_price || 0),
  0
);

const monthlyRevenue = Object.values(
  orders.reduce((months, order) => {
    if (!order.booking_date) return months;

    const date = new Date(order.booking_date);
    if (Number.isNaN(date.getTime())) return months;

    const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;

    if (!months[key]) {
      months[key] = {
        month: date.toLocaleDateString("en-IN", {
          month: "short",
          year: "numeric",
        }),
        revenue: 0,
        shipments: 0,
        sortKey: key,
      };
    }

    months[key].revenue += Number(order.freight_price || 0);
    months[key].shipments += 1;

    return months;
  }, {})
).sort((a, b) => a.sortKey.localeCompare(b.sortKey));

const routeGroups = orders.reduce((routes, order) => {
  const origin = (order.origin || "Unknown").trim();
  const destination = (order.destination || "Unknown").trim();
  const key = `${origin.toLowerCase()}|${destination.toLowerCase()}`;

  if (!routes[key]) {
    routes[key] = {
      route: `${origin} → ${destination}`,
      revenue: 0,
      shipments: 0,
    };
  }

  routes[key].revenue += Number(order.freight_price || 0);
  routes[key].shipments += 1;

  return routes;
}, {});

const routeRevenue = Object.values(routeGroups)
  .sort((a, b) => b.revenue - a.revenue)
  .slice(0, 8);

const clientRevenue = clientData
  .map((client) => ({
    client: client.name,
    revenue: client.totalRevenue,
    shipments: client.totalShipments,
  }))
  .sort((a, b) => b.revenue - a.revenue)
  .slice(0, 8);


  const inTransit = orders.filter(
    (order) =>
      String(order.status || order.shipment_status || "")
        .trim()
        .toLowerCase()
        .replaceAll("_", " ") === "in transit"
  ).length;

  const generatedEwayBills = orders.filter(
    (order) => order.eway_bill_status === "Generated"
  ).length;

  const averageRevenue = orders.length
    ? totalRevenue / orders.length
    : 0;

  const uniqueRoutes = Object.keys(routeGroups).length;

  const repeatClients = clientData.filter(
    (client) => client.totalShipments > 1
  ).length;

  const isBookingActive = bookingPages.includes(active);

  const isNavActive = (item) => {
    if (item.name === "Booking") return isBookingActive;
    return active === item.page;
  };

  const visibleNavItems = navItems.filter((item) => {
    if (item.name === "Booking") {
      return bookingPages.some((page) => canAccess(page));
    }

    return canAccess(item.page);
  });

  const visibleQuickAccess = quickAccessItems.filter((item) =>
    canAccess(item.page)
  );

  const bookingMenuItems = [
    { label: "New Entry", icon: FilePlus },
    { label: "Volumetric Calculation", icon: Calculator },
    { label: "Booking List", icon: ClipboardList },
    { label: "Rate Search", icon: Search },
  ].filter((item) => canAccess(item.label));

  if (authChecking || (currentUser && showLoadingScreen)) {
    return (
      <div className="smart-loading">
        <div className="smart-loading-logo">
          SMARTLOGIX<span>AI</span>
        </div>
        {loginSuccessMessage && (
  <div
    style={{
      marginTop: "20px",
      padding: "12px 24px",
      background: "#dcfce7",
      color: "#166534",
      border: "1px solid #86efac",
      borderRadius: "10px",
      fontWeight: "700",
      fontSize: "15px",
      textAlign: "center",
      boxShadow: "0 4px 15px rgba(22, 101, 52, 0.12)",
    }}
  >
    ✓“ {loginSuccessMessage}
  </div>
)}
        <div className="smart-loading-spinner"></div>
        <div className="smart-loading-text">
          CONNECTING GLOBAL OPERATIONS...
        </div>
      </div>
    );
  }

  if (!currentUser && !showLogin) {
    return (
<CustomerWebsite
  onLogin={(role) => openLogin(role)}
/>
    );
  }

  if (!currentUser && showLogin) {
    return (
      <div className="smart-login-page">
        <div className="login-background-grid"></div>
        <div className="login-glow login-glow-one"></div>
        <div className="login-glow login-glow-two"></div>

        <div className="login-visual">
          <div className="login-brand">
            <div className="login-brand-icon">
              <Anchor size={27} />
            </div>
            <div>
              <h2>SMARTLOGIX<span>AI</span></h2>
              <small>GLOBAL SHIPPING INTELLIGENCE</small>
            </div>
          </div>

          <div className="login-hero-content">
            <span className="login-eyebrow">
              <Globe size={15} />
              INTELLIGENT LOGISTICS PLATFORM
            </span>

            <h1>
              Moving the world.
              <br />
              <span>Connecting possibilities.</span>
            </h1>

            <p>
              Manage global shipments, monitor freight operations
              and make smarter logistics decisions with SMARTLOGIX.
            </p>

            <div className="login-feature-list">
              <div>
                <ShieldCheck size={19} />
                <span>Secure Operations</span>
              </div>
              <div>
                <Globe size={19} />
                <span>Global Shipment Intelligence</span>
              </div>
              <div>
                <Truck size={19} />
                <span>Real-time Logistics Management</span>
              </div>
            </div>
          </div>

          <div className="login-globe-art">
            <div className="login-orbit login-orbit-one"></div>
            <div className="login-orbit login-orbit-two"></div>
            <div className="login-globe">
              <Globe size={125} strokeWidth={0.8} />
            </div>
            <div className="login-floating-icon login-ship-icon">
              <Ship size={27} />
            </div>
            <div className="login-floating-icon login-anchor-icon">
              <Anchor size={23} />
            </div>
          </div>

          <div className="login-bottom-text">
            SMART LOGISTICS. CONNECTED OPERATIONS.
          </div>
        </div>

        <div className="login-form-side">
          <form className="login-glass-card" onSubmit={handleLogin}>
            <div className="login-mobile-brand">
              <Anchor size={25} />
              <strong>SMARTLOGIX<span>AI</span></strong>
            </div>

            <div className="login-card-icon">
              <ShieldCheck size={28} />
            </div>

            <span className="login-card-eyebrow">
              SECURE WORKSPACE ACCESS
            </span>

            <h2>Welcome {selectedLoginRole ? selectedLoginRole.charAt(0).toUpperCase() + selectedLoginRole.slice(1) : "back"}</h2>
            <p className="login-card-description">
              Sign in to access your {selectedLoginRole} workspace.
            </p>

            <div className="login-input-group">
              <label htmlFor="login-username">Username</label>
              <input
                id="login-username"
                type="text"
                value={loginUsername}
                onChange={(e) => setLoginUsername(e.target.value)}
                placeholder={
                  loginUsername
                    ? "Registered username"
                    : "Enter your username"
                }
                autoComplete="off"
                readOnly={false}
                required
              />
               </div>

            <div className="login-input-group">
              <label htmlFor="login-password">Password</label>
              <input
                id="login-password"
                type="password"
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                placeholder="Enter your password"
                autoComplete="current-password"
                required
              />
            </div>

            {loginError && (
              <div className="login-error">{loginError}</div>
            )}

            <button
              type="submit"
              className="login-submit-button"
              disabled={loginLoading}
            >
              {loginLoading ? (
                <>
                  <span className="login-button-spinner"></span>
                  Authenticating...
                </>
              ) : (
                <>
                  Login
                  <ArrowUpRight size={19} />
                </>
              )}
            </button>

            <button
              type="button"
              className="login-back-button"
onClick={() => {
  setShowLogin(false);
  setSelectedLoginRole("");
  setLoginError("");
}}
            >
              Back to Website
            </button>

            <div className="login-security-note">
              <ShieldCheck size={16} />
              Secure authentication protected workspace
            </div>

            <div className="login-card-footer">
              Â© 2026 SMARTLOGIX Â· GLOBAL SHIPPING INTELLIGENCE
            </div>
          </form>
        </div>
      </div>
    );
  }

  if (currentUser && !canAccess(active)) {
    return (
      <div className="smart-loading">
        <div className="smart-loading-logo">
          SMARTLOGIX<span>AI</span>
        </div>
        <p>Redirecting to your permitted workspace...</p>
        <button
          className="hero-button"
          onClick={() => navigateTo(defaultPage(userRole))}
        >
          Open My Workspace
        </button>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header className="smart-top-navigation">
        <div className="top-navigation-brand">
          <div className="brand-icon">
            <Anchor size={25} />
          </div>

          <div className="top-brand-text">
            <h2>SMARTLOGIX<span>AI</span></h2>
            <small>GLOBAL SHIPPING INTELLIGENCE</small>
          </div>
        </div>

        <button
          type="button"
          className="mobile-nav-toggle"
          onClick={() => setMobileNavOpen((previous) => !previous)}
          aria-label="Toggle navigation"
        >
          <span></span>
          <span></span>
          <span></span>
        </button>

        <nav
          className={`smart-horizontal-nav ${
            mobileNavOpen ? "mobile-open" : ""
          }`}
        >
          {visibleNavItems.map((item) => {
            const Icon = item.icon;

            if (item.name === "Booking") {
              return (
                <div className="top-booking-group" key="Booking">
                  <button
                    type="button"
                    className={`top-nav-item ${
                      isNavActive(item) ? "active" : ""
                    }`}
                    onClick={() =>
                      setBookingMenuOpen((previous) => !previous)
                    }
                    aria-expanded={bookingMenuOpen}
                  >
                    <Icon size={17} />
                    <span>Booking</span>
                    <ChevronDown
                      size={15}
                      className={
                        bookingMenuOpen ? "booking-chevron-open" : ""
                      }
                    />
                  </button>

                  {bookingMenuOpen && (
                    <div className="top-booking-dropdown">
                      {bookingMenuItems.map((entry) => {
                        const EntryIcon = entry.icon;

                        return (
                          <button
                            type="button"
                            key={entry.label}
                            className={`top-booking-dropdown-item ${
                              active === entry.label ? "active" : ""
                            }`}
                            onClick={() => navigateTo(entry.label)}
                          >
                            <EntryIcon size={16} />
                            <span>{entry.label}</span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            }

            return (
              <button
                type="button"
                key={item.name}
                className={`top-nav-item ${
                  isNavActive(item) ? "active" : ""
                }`}
                onClick={() => navigateTo(item.page)}
              >
                <Icon size={17} />
                <span>{item.name}</span>
              </button>
            );
          })}

          {userRole === "accounts" && (
            <button
              type="button"
              className={`top-nav-item ${
                active === "Accounts Dashboard" ? "active" : ""
              }`}
              onClick={() => navigateTo("Accounts Dashboard")}
            >
              <LayoutDashboard size={17} />
              <span>Accounts Dashboard</span>
            </button>
          )}
        </nav>
      </header>

      <main className="main-content">
        <div className="utility-bar">
          <div className="utility-contact">
            <span>
              <Globe size={14} />
              Global Shipping & Logistics Platform
            </span>
            <span className="utility-divider">|</span>
            <span>
              <ShieldCheck size={14} />
              Secure Demo Environment
            </span>
          </div>

          <div className="utility-right">
            <span>SMARTLOGIX</span>
            <span className="utility-divider">|</span>
            <span>India</span>
          </div>
        </div>

        <header className="topbar">
          <div>
            <p className="breadcrumb">
              SMARTLOGIX / {active.toUpperCase()}
            </p>
            <h1>
              {active === "Dashboard"
                ? "Admin Dashboard"
                : active}
            </h1>
          </div>

          <div className="top-actions">
            <button
              className="icon-button"
              onClick={() => loadData(true)}
              title="Refresh data"
              disabled={refreshing}
            >
              <RefreshCw
                size={18}
                className={refreshing ? "refresh-spinning" : ""}
              />
            </button>

            <div className="profile">
              <div className="avatar">
                {(
                  currentUser?.full_name ||
                  currentUser?.username ||
                  "U"
                )
                  .charAt(0)
                  .toUpperCase()}
              </div>

              <div>
                <strong>
                  {currentUser?.full_name || currentUser?.username}
                </strong>
                <small>
                  {currentUser?.role
                    ? currentUser.role.charAt(0).toUpperCase() +
                      currentUser.role.slice(1)
                    : "User"}
                </small>
              </div>

              <button
                className="icon-button"
                title="Logout"
                onClick={handleLogout}
              >
                <LogOut size={18} />
              </button>
            </div>
          </div>
        </header>

        
        
        {message && (
          <div className="app-alert" role="status">
            <span>{message}</span>
            <button
              type="button"
              onClick={() => setMessage("")}
              aria-label="Dismiss message"
            >
              Ã—
            </button>
          </div>
        )}



        {/* ADMIN DASHBOARD */}
        {active === "Dashboard" && userRole === "admin" && (
          <>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "minmax(0, 1fr) minmax(240px, 260px)",
                gap: "16px",
                alignItems: "stretch",
                marginBottom: "24px",
              }}
            >
              {/* LEFT SIDE - HERO BANNER */}
              <section className="hero-banner">
                <div>
                  <span className="eyebrow">
                    INTELLIGENT LOGISTICS PLATFORM
                  </span>

                  <h2>
                    Navigate global trade
                    <br />
                    with <span>intelligence.</span>
                  </h2>

                  <p>
                    Monitor shipments, optimize freight operations and
                    manage your global logistics network.
                  </p>

                  <button
                    className="hero-button"
                    onClick={() => navigateTo("Shipments")}
                  >
                    Explore Shipments <ArrowUpRight size={17} />
                  </button>
                </div>

                <div className="hero-art">
                  <div className="orbit orbit-one"></div>
                  <div className="orbit orbit-two"></div>
                  <Ship size={105} strokeWidth={1.1} />
                  <span className="hero-tag">GLOBAL NETWORK</span>
                </div>
              </section>

              {/* RIGHT SIDE - COMPACT NOTIFICATIONS */}
              <AutomationAlerts />
            </div>

            {/* LIVE OVERVIEW */}
            <div className="section-heading">
              <div>
                <span className="eyebrow">LIVE OVERVIEW</span>
                <h2>Performance at a glance</h2>
              </div>

              <span className="live-badge">
                <i></i> LIVE DATA
              </span>
            </div>

            {/* KPI CARDS */}
            <section className="kpi-grid">
              <KPI
                title="Total Bookings"
                value={orders.length}
                icon={<Package />}
                color="blue"
                note="Accessible booking records"
              />

              <KPI
                title="Total Freight Value"
                value={formatINR(
                  orders.reduce(
                    (total, order) =>
                      total + Number(order.freight_price || 0),
                    0
                  )
                )}
                icon={<CreditCard />}
                color="purple"
                note="Freight value of bookings"
              />

              <KPI
                title="E-Way Bills"
                value={ewayBills.length}
                icon={<FileText />}
                color="green"
                note="Available E-Way Bill records"
              />

              <KPI
                title="Delivered Bookings"
                value={orders.filter(
                  (order) => order.shipment_status === "Delivered"
                ).length}
                icon={<Truck />}
                color="orange"
                note="Delivered shipments"
              />
            </section>

            {/* RECENT BOOKINGS */}
            <section className="panel orders-panel">
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">BOOKING OVERVIEW</span>
                  <h3>Recent Booking Records</h3>
                </div>

                <button
                  className="view-all"
                  onClick={() => navigateTo("Booking List")}
                >
                  View bookings <ArrowUpRight size={15} />
                </button>
              </div>

              {loading ? (
                <p className="empty-state">Loading records...</p>
              ) : (
                <OrderTable orders={orders.slice(0, 6)} />
              )}
            </section>
          </>
        )}


        {/* ADMIN SHIPMENT MANAGEMENT */}
        {active === "Shipments" && ["admin", "operations", "crm"].includes(userRole) && (
          <section className="panel orders-panel">
            <div className="panel-heading orders-heading">
              <div>
                <span className="eyebrow">ORDER MANAGEMENT</span>
                <h3>All Shipments ({filteredOrders.length})</h3>
              </div>
              <button
                className="icon-button"
                onClick={() => loadData(true)}
                title="Refresh shipments"
                disabled={refreshing}
              >
                <RefreshCw size={18} />
              </button>
            </div>

            <div className="shipment-filters">
              <div className="search-box">
                <Search size={16} />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search Order ID, client or route..."
                />
              </div>

              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="shipment-status-filter"
              >
                <option value="All">All Statuses</option>
                {SHIPMENT_STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
            </div>

            {loading ? (
              <p className="empty-state">Loading shipments...</p>
            ) : (
              <ShipmentManagementTable
                orders={filteredOrders}
                statusDrafts={statusDrafts}
                setStatusDrafts={setStatusDrafts}
                onUpdate={handleStatusUpdate}
                onDelete={handleDelete}
                savingOrder={savingOrder}
              />
            )}
          </section>
        )}

        {/* ADMIN ONLY E-WAY BILL MANAGEMENT */}
        {active === "E-Way Bill Management" && userRole === "admin" && (
          <EwayBillManagement />
        )}


        {/* ACCOUNTS READ-ONLY E-WAY BILL LIST */}
        {active === "E-Way Bill Management" && userRole === "accounts" && (
          <section className="panel orders-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">FINANCE RECORDS</span>
                <h3>E-Way Bill Management</h3>
                <p>Monitor generated and pending E-Way Bill records.</p>
              </div>
              <span className="chart-label">READ ONLY</span>
            </div>

            {loading ? (
              <p className="empty-state">Loading E-Way Bill records...</p>
            ) : (
              <>
                <div style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
                  gap: "16px",
                  margin: "20px 0"
                }}>
                  <div className="panel" style={{ padding: "12px", }}>
                    <span className="eyebrow">TOTAL RECORDS</span>
                    <h2>{ewayBills.length}</h2>
                    <span>All E-Way Bill records</span>
                  </div>

                  <div className="panel" style={{ padding: "12px", }}>
                    <span className="eyebrow">GENERATED</span>
                    <h2 style={{ color: "#16a34a" }}>
  {ewayBills.filter(bill =>
    String(bill.eway_bill_status || bill.status || "")
      .trim()
      .toLowerCase() === "generated"
  ).length}
</h2>
                    <span>Successfully generated</span>
                  </div>

                  <div className="panel" style={{ padding: "12px", }}>
                    <span className="eyebrow">PENDING</span>
                    <h2 style={{ color: "#d97706" }}>
  {ewayBills.filter(bill =>
    String(bill.eway_bill_status || bill.status || "")
      .trim()
      .toLowerCase() === "pending"
  ).length}
</h2>
                    <span>Awaiting generation</span>
                  </div>
                </div>

                <div className="panel-heading">
                  <div>
                    <span className="eyebrow">RECORD OVERVIEW</span>
                    <h3>E-Way Bill Records</h3>
                  </div>
                  <span className="chart-label">
                    {ewayBills.length} Records
                  </span>
                </div>

                {ewayBills.length === 0 ? (
                  <p className="empty-state">
                    No E-Way Bill records found.
                  </p>
                ) : (
                  <EwayBillTable bills={ewayBills} orders={orders} />
                )}
              </>
            )}
          </section>
        )}



        {active === "Shipment Tracking" && ["admin", "operations", "crm"].includes(userRole) && (
          <Tracking />
        )}

        {active === "New Entry" && ["admin", "operations", "crm"].includes(userRole) && (
  <NewEntry />
)}
        {active === "Volumetric Calculation" && ["admin", "operations", "crm"].includes(userRole) && (
  <VolumetricCalculator />
)}

        {/* BOOKING LIST: ADMIN, ACCOUNTS, CLIENT */}
        {active === "Booking List" &&
          ["admin", "accounts", "operations", "crm"].includes(userRole) && (
            <section className="panel orders-panel">
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">
                    {userRole === "client"
                      ? "MY BOOKINGS"
                      : userRole === "accounts"
                      ? "ACCOUNTS VIEW"
                      : "BOOKING MANAGEMENT"}
                  </span>
                  <h3>
                    {userRole === "client"
                      ? "My Booking List"
                      : "Booking List"}{" "}
                    ({orders.length})
                  </h3>
                </div>
                <button
                  className="icon-button"
                  onClick={() => loadData(true)}
                  title="Refresh bookings"
                  disabled={refreshing}
                >
                  <RefreshCw size={18} />
                </button>
              </div>

              {loading ? (
                <p className="empty-state">Loading bookings...</p>
              ) : (
                <OrderTable
  orders={orders}
  onSelect={setSelectedOrder}
/>
              )}
            </section>
          )}

        {active === "Rate Search" && ["admin", "operations", "crm"].includes(userRole) && <RateSearch />}
        {active === "Pincode" && ["admin", "operations", "crm"].includes(userRole) && <Pincode />}
        {active === "POD" && ["admin", "operations", "crm"].includes(userRole) && <POD />}
        {active === "Reports" && ["admin", "crm", "accounts"].includes(userRole) && <Reports />}


{/* ACCOUNTS DASHBOARD */}
{active === "Accounts Dashboard" && userRole === "accounts" && (
  <>
    <section className="kpi-grid">
      <KPI
        title="Total Invoices"
        value={financeSummary?.total_invoices ?? 0}
        icon={<FileText />}
        color="blue"
        note="Invoices generated"
      />

      <KPI
        title="Invoice Amount"
        value={formatINR(financeSummary?.invoice_amount)}
        icon={<CreditCard />}
        color="green"
        note="Total invoiced amount"
      />

      <KPI
        title="Total Paid"
        value={formatINR(financeSummary?.total_paid)}
        icon={<CreditCard />}
        color="green"
        note={`${financeSummary?.paid_invoices ?? 0} fully paid`}
      />

      <KPI
        title="Outstanding"
        value={formatINR(financeSummary?.total_outstanding)}
        icon={<ClipboardList />}
        color="orange"
        note="Payment pending"
      />
    </section>

    <section className="panel orders-panel">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">FINANCIAL OVERVIEW</span>
          <h3>Accounts Management</h3>
          <p>Monitor invoices and payment records.</p>
        </div>
      </div>

      <FinanceInvoiceTable invoices={invoices} />
    </section>
  </>
)}

        
{active === "Invoice & Payment" && ["admin", "accounts"].includes(userRole) && (
  <>
    <section className="kpi-grid">
      <KPI
        title="Invoice Amount"
        value={formatINR(financeSummary?.invoice_amount)}
        icon={<FileText />}
        color="blue"
        note={`${financeSummary?.total_invoices ?? 0} invoices`}
      />

      <KPI
        title="Total Paid"
        value={formatINR(financeSummary?.total_paid)}
        icon={<CreditCard />}
        color="green"
        note={`${financeSummary?.paid_invoices ?? 0} fully paid`}
      />

      <KPI
        title="Outstanding"
        value={formatINR(financeSummary?.total_outstanding)}
        icon={<CreditCard />}
        color="orange"
        note="Amount yet to be received"
      />

      <KPI
        title="Partial Payments"
        value={financeSummary?.partially_paid ?? 0}
        icon={<ClipboardList />}
        color="purple"
        note="Partially paid invoices"
      />
    </section>

    <FinanceManagement
      orders={orders}
      invoices={invoices}
      onRefresh={loadData}
    />

    <FinanceInvoiceTable invoices={invoices} />
  </>
)}


{active === "Staff Management" && userRole === "admin" && (
  <section className="panel orders-panel" style={{ padding: "24px" }}>
    <div className="panel-heading">
      <div>
        <span className="eyebrow">USER ADMINISTRATION</span>
        <h3>Create Operations Account</h3>
        <p>Create a separate login account for the Operations team.</p>
      </div>
    </div>

    <form
      onSubmit={handleCreateStaff}
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
        gap: "16px",
        marginTop: "20px",
      }}
    >
      <label>
        Full Name
        <input
          type="text"
          value={staffFullName}
          onChange={(e) => setStaffFullName(e.target.value)}
          placeholder="Enter full name"
          minLength={2}
          required
          style={{ width: "100%", padding: "12px", marginTop: "6px" }}
        />
      </label>

      <label>
        Username
        <input
          type="text"
          value={staffUsername}
          onChange={(e) => setStaffUsername(e.target.value)}
          placeholder="Enter username"
          minLength={3}
          required
          style={{ width: "100%", padding: "12px", marginTop: "6px" }}
        />
      </label>

      <label>
        Email (Optional)
        <input
          type="email"
          value={staffEmail}
          onChange={(e) => setStaffEmail(e.target.value)}
          placeholder="Enter email"
          style={{ width: "100%", padding: "12px", marginTop: "6px" }}
        />
      </label>

      <label>
        Temporary Password
        <input
          type="password"
          value={staffPassword}
          onChange={(e) => setStaffPassword(e.target.value)}
          placeholder="Minimum 4 characters"
          minLength={4}
          required
          style={{ width: "100%", padding: "12px", marginTop: "6px" }}
        />
      </label>

      <div style={{ gridColumn: "1 / -1" }}>
        <p><strong>Account Role:</strong> Operations</p>

        <button type="submit" disabled={staffSaving}>
          {staffSaving ? "Creating..." : "Create Operations Account"}
        </button>
      </div>
    </form>

    {staffMessage && (
      <p style={{ marginTop: "16px" }} role="status">
        {staffMessage}
      </p>
    )}
  </section>
)}

        {/* CRM CLIENT DIRECTORY */}
        {active === "Clients" &&
          (userRole === "admin" || userRole === "crm") && (
            <section className="panel orders-panel">
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">CLIENT DIRECTORY</span>
                  <h3>
                    Shipping Clients ({userRole === "crm"
                      ? crmClients.length
                      : clientData.length})
                  </h3>
                </div>
                <button
                  className="icon-button"
                  onClick={() => loadData(true)}
                  title="Refresh clients"
                  disabled={refreshing}
                >
                  <RefreshCw size={18} />
                </button>
              </div>

              {userRole === "admin" && (
                <section className="kpi-grid client-kpis">
                  <KPI
                    title="Total Clients"
                    value={clientData.length}
                    icon={<Users />}
                    color="blue"
                    note="Unique shipping clients"
                  />
                  <KPI
                    title="Client Shipments"
                    value={orders.length}
                    icon={<Package />}
                    color="green"
                    note="Total booked shipments"
                  />
                  <KPI
                    title="Client Revenue"
                    value={formatINR(
                      clientData.reduce(
                        (total, client) =>
                          total + client.totalRevenue,
                        0
                      )
                    )}
                    icon={<BarChart3 />}
                    color="purple"
                    note="Combined freight value"
                  />
                  <KPI
                    title="Repeat Clients"
                    value={repeatClients}
                    icon={<RefreshCw />}
                    color="orange"
                    note="More than one shipment"
                  />
                </section>
              )}

              {loading ? (
                <p className="empty-state">Loading clients...</p>
              ) : userRole === "crm" && crmClients.length === 0 ? (
                <p className="empty-state">No clients found.</p>
              ) : userRole === "crm" ? (
                <div className="client-grid">
                  {crmClients.map((client, index) => {
                    const name =
                    client.customer_name ||
                    client.client_name ||
                    client.name ||
                    "Unknown Client";

                    const email =
                    client.customer_email ||
                    client.client_email ||
                    client.email ||
                    "Email not added";

                    const code =
                    client.client_code ||
                    client.clientCode ||
                    "Not Available";

                    const count =
                    client.total_shipments ??
                    client.total_shipments_count ??
                    client.total_bookings ??
                    client.total_shipments ??
                    client.booking_count ??
  0;

                    return (
                      <div
                        className="client-card"
                        key={client.client_code || client.client_email || client.email || index}
                      >
                        <div className="client-card-header">
                          <div className="avatar">
                            {name.charAt(0).toUpperCase()}
                          </div>
                          <div>
                            <strong>{name}</strong>
                            <small>{email}</small>
                             <small>Client Code: {code}</small>
                          </div>
                        </div>

                        <div className="client-details">
                          <p>
                            Total Bookings
                            <strong>{count}</strong>
                          </p>
                          <p>
                            Last Booking
                            <strong>
                              {client.last_booking_date
                                ? new Date(
                                    client.last_booking_date
                                  ).toLocaleDateString("en-IN")
                                : "-"}
                            </strong>
                          </p>
                        </div>

                        <div className="shipment-action-buttons client-actions">
                          <button
                            className="shipment-save-button"
                            onClick={() => openCustomerHistory(client)}
                          >
                            <Eye size={15} /> History
                          </button>

                          <button
                            className="shipment-save-button"
                            onClick={() => openCustomerEdit(client)}
                          >
                            <Pencil size={15} /> Edit
                          </button>
                        </div>
                      </div>
                    );
                    })}
                    
                </div>
              ) : (
                <div className="client-grid">
                  {clientData.map((client) => (
                    <div className="client-card" key={client.key}>
                      <div className="client-card-header">
                        <div className="avatar">
                          {client.name.charAt(0).toUpperCase()}
                        </div>
                        <div>
                          <strong>{client.name}</strong>
                          <small>{client.email}</small>
                        </div>
                      </div>

                      <div className="client-details">
                        <p>
                          Total Shipments
                          <strong>{client.totalShipments}</strong>
                        </p>
                        <p>
                          Freight Revenue
                          <strong>
                            {formatINR(client.totalRevenue)}
                          </strong>
                        </p>
                      </div>

                      <details className="client-history-details">
                        <summary>View Shipment History</summary>
                        <div className="client-history">
                          {client.shipments.map((shipment) => (
                            <div
                              className="client-shipment"
                              key={shipment.order_id}
                            >
                              <strong>{shipment.order_id}</strong>
                              <p>
                                {shipment.origin} → {shipment.destination}
                              </p>
                              <p>
                                Freight: {formatINR(shipment.freight_price)}
                              </p>
                              <span className="status-pill">
                                {shipment.shipment_status}
                              </span>
                            </div>
                          ))}
                        </div>
                      </details>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

        {/* CRM CLIENT HISTORY MODAL */}
        {clientModal === "history" && (
          <div className="crm-modal-backdrop">
            <div className="crm-modal">
              <div className="crm-modal-header">
                <div>
                  <span className="eyebrow">CLIENT INFORMATION</span>
                  <h2>
                    {selectedCustomer?.client_name ||
                      selectedCustomer?.name ||
                      "Customer"}{" "}
                    - Booking History
                  </h2>
                </div>
                <button
                  className="icon-button"
                  onClick={() => setCustomerModal("")}
                  aria-label="Close history"
                >
                  <X size={20} />
                </button>
              </div>

              {crmBookings.length === 0 ? (
                <p className="empty-state">
                  No booking history found for this client.
                </p>
              ) : (
                <OrderTable orders={crmBookings} />
              )}
            </div>
          </div>
        )}

        {/* CRM CLIENT EDIT MODAL */}
        {clientModal === "edit" && (
          <div className="crm-modal-backdrop">
            <form className="crm-modal" onSubmit={handleCustomerUpdate}>
              <div className="crm-modal-header">
                <div>
                  <span className="eyebrow">CLIENT MANAGEMENT</span>
                  <h2>Update Client Details</h2>
                </div>
                <button
                  type="button"
                  className="icon-button"
                  onClick={() => setCustomerModal("")}
                  aria-label="Close edit form"
                >
                  <X size={20} />
                </button>
              </div>

              <div className="login-input-group">
                <label htmlFor="crm-client-name">Client Name</label>
                <input
                  id="crm-client-name"
                  type="text"
                  value={clientName}
                  onChange={(e) => setCustomerName(e.target.value)}
                  placeholder="Enter client name"
                  minLength={2}
                  maxLength={150}
                  required
                />
              </div>

              <div className="login-input-group">
                <label htmlFor="crm-client-email">Client Name</label>
                <input
                  id="crm-client-email"
                  type="email"
                  value={clientEmail}
                  onChange={(e) => setCustomerEmail(e.target.value)}
                  placeholder="Enter client name"
                  required
                />
              </div>

              <div className="shipment-action-buttons">
                <button
                  type="submit"
                  className="shipment-save-button"
                  disabled={clientSaving}
                >
                  {clientSaving ? "Updating..." : "Save Changes"}
                </button>

                <button
                  type="button"
                  className="shipment-delete-button"
                  onClick={() => setCustomerModal("")}
                  disabled={clientSaving}
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        )}

        
        {/* ADMIN ANALYTICS */}
        {active === "Analytics" && userRole === "admin" && (
          <>
            <div className="section-heading">
              <div>
                <span className="eyebrow">BUSINESS INTELLIGENCE</span>
                <h2>Freight Analytics & Insights</h2>
              </div>

              <button
                className="icon-button"
                onClick={() => loadData(true)}
                title="Refresh analytics"
                disabled={refreshing}
              >
                <RefreshCw size={18} />
              </button>
            </div>

            {loading ? (
              <p className="empty-state">Loading analytics...</p>
            ) : (
              <>
                {/* KPI CARDS */}
                <section className="kpi-grid">
                  <KPI
                    title="Total Freight Revenue"
                    value={formatINR(totalRevenue)}
                    icon={<BarChart3 />}
                    color="blue"
                    note="Revenue from all bookings"
                  />

                  <KPI
                    title="Average Shipment Value"
                    value={formatINR(averageRevenue)}
                    icon={<Package />}
                    color="purple"
                    note="Average freight per order"
                  />

                  <KPI
                    title="Active Routes"
                    value={uniqueRoutes}
                    icon={<Globe />}
                    color="green"
                    note="Unique shipping routes"
                  />

                  <KPI
                    title="Repeat Clients"
                    value={repeatClients}
                    icon={<Users />}
                    color="orange"
                    note="Clients with multiple orders"
                  />
                </section>

                {/* MONTHLY REVENUE */}
                <section className="panel orders-panel analytics-panel">
                  <div className="panel-heading">
                    <div>
                      <span className="eyebrow">REVENUE PERFORMANCE</span>
                      <h3>Monthly Revenue Trend</h3>
                    </div>
                    <span className="chart-label">BY MONTH</span>
                  </div>

                  <div className="chart-area analytics-chart">
                    {monthlyRevenue.length ? (
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart
                          data={monthlyRevenue}
                          margin={{ top: 15, right: 25, left: 15, bottom: 5 }}
                        >
                          <defs>
                            <linearGradient
                              id="monthlyRevenueFill"
                              x1="0"
                              y1="0"
                              x2="0"
                              y2="1"
                            >
                              <stop
                                offset="0%"
                                stopColor="#1677D2"
                                stopOpacity={0.35}
                              />
                              <stop
                                offset="95%"
                                stopColor="#1677D2"
                                stopOpacity={0.02}
                              />
                            </linearGradient>
                          </defs>

                          <CartesianGrid
                            strokeDasharray="3 3"
                            stroke="#e9eef5"
                          />

                          <XAxis
                            dataKey="month"
                            tick={{ fontSize: 11 }}
                          />

                          <YAxis
                            tickFormatter={formatINR}
                            tick={{ fontSize: 11 }}
                            width={90}
                          />

                          <Tooltip
                            formatter={(value) => [
                              formatINR(value),
                              "Monthly Revenue",
                            ]}
                          />

                          <Area
                            type="monotone"
                            dataKey="revenue"
                            name="Monthly Revenue"
                            stroke="#1677D2"
                            strokeWidth={3}
                            fill="url(#monthlyRevenueFill)"
                            activeDot={{ r: 6 }}
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    ) : (
                      <p className="empty-state">
                        No valid booking dates available for monthly analysis.
                      </p>
                    )}
                  </div>
                </section>

                {/* ROUTE AND CLIENT REVENUE */}
                <section className="chart-grid analytics-grid">
                  {/* ROUTE REVENUE */}
                  <div className="panel analytics-panel">
                    <div className="panel-heading">
                      <div>
                        <span className="eyebrow">ROUTE PERFORMANCE</span>
                        <h3>Route-wise Revenue</h3>
                      </div>
                      <span className="chart-label">TOP 8 ROUTES</span>
                    </div>

                    <div className="chart-area analytics-chart">
                      {routeRevenue.length ? (
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart
                            data={routeRevenue}
                            layout="vertical"
                            margin={{
                              top: 10,
                              right: 30,
                              left: 15,
                              bottom: 10,
                            }}
                          >
                            <CartesianGrid
                              strokeDasharray="3 3"
                              stroke="#e9eef5"
                            />

                            <XAxis
                              type="number"
                              tickFormatter={formatINR}
                              tick={{ fontSize: 10 }}
                            />

                            <YAxis
                              type="category"
                              dataKey="route"
                              width={145}
                              tick={{ fontSize: 10 }}
                            />

                            <Tooltip
                              formatter={(value) => [
                                formatINR(value),
                                "Route Revenue",
                              ]}
                            />

                            <Bar
                              dataKey="revenue"
                              name="Route Revenue"
                              fill="#1677D2"
                              radius={[0, 6, 6, 0]}
                            />
                          </BarChart>
                        </ResponsiveContainer>
                      ) : (
                        <p className="empty-state">
                          No route data available.
                        </p>
                      )}
                    </div>
                  </div>

                  {/* CLIENT REVENUE */}
                  <div className="panel analytics-panel">
                    <div className="panel-heading">
                      <div>
                        <span className="eyebrow">CLIENT PERFORMANCE</span>
                        <h3>Client-wise Revenue</h3>
                      </div>
                      <span className="chart-label">TOP 8 CLIENTS</span>
                    </div>

                    <div className="chart-area analytics-chart">
                      {clientRevenue.length ? (
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart
                            data={clientRevenue}
                            layout="vertical"
                            margin={{
                              top: 10,
                              right: 30,
                              left: 15,
                              bottom: 10,
                            }}
                          >
                            <CartesianGrid
                              strokeDasharray="3 3"
                              stroke="#e9eef5"
                            />

                            <XAxis
                              type="number"
                              tickFormatter={formatINR}
                              tick={{ fontSize: 10 }}
                            />

                            <YAxis
                              type="category"
                              dataKey="client"
                              width={115}
                              tick={{ fontSize: 11 }}
                            />

                            <Tooltip
                              formatter={(value) => [
                                formatINR(value),
                                "Client Revenue",
                              ]}
                            />

                            <Bar
                              dataKey="revenue"
                              name="Client Revenue"
                              fill="#2563EB"
                              radius={[0, 6, 6, 0]}
                            />
                          </BarChart>
                        </ResponsiveContainer>
                      ) : (
                        <p className="empty-state">
                          No client revenue data available.
                        </p>
                      )}
                    </div>
                  </div>
                </section>

                {/* SHIPMENT STATUS */}
                <section className="panel orders-panel analytics-panel">
                  <div className="panel-heading">
                    <div>
                      <span className="eyebrow">OPERATIONAL PERFORMANCE</span>
                      <h3>Shipment Status Analysis</h3>
                    </div>
                  </div>

                  <div className="analytics-status-layout">
                    <div className="analytics-status-chart">
                      <ResponsiveContainer width="100%" height="100%">
                        <PieChart>
                          <Pie
                            data={statusData}
                            dataKey="value"
                            nameKey="name"
                            innerRadius={65}
                            outerRadius={100}
                            paddingAngle={4}
                          >
                            {statusData.map((entry, index) => (
                              <Cell
                                key={entry.name}
                                fill={CHART_COLORS[index]}
                              />
                            ))}
                          </Pie>

                          <Tooltip />
                          <Legend />
                        </PieChart>
                      </ResponsiveContainer>
                    </div>

                    <div className="analytics-status-summary">
                      {statusData.map((item, index) => {
                        const total = statusData.reduce(
                          (sum, status) => sum + status.value,
                          0
                        );

                        const percentage = total
                          ? ((item.value / total) * 100).toFixed(1)
                          : "0.0";

                        return (
                          <div
                            className="analytics-status-item"
                            key={item.name}
                          >
                            <i
                              style={{
                                background: CHART_COLORS[index],
                              }}
                            ></i>

                            <span>{item.name}</span>

                            <strong>
                              {item.value} ({percentage}%)
                            </strong>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </section>
              </>
            )}
          </>
        )}

       
<footer className="smart-footer" id="smartlogix-footer">

{/* BOOKING DETAILS MODAL */}
{selectedOrder && (
  <div
    onClick={() => setSelectedOrder(null)}
    style={{
      position: "fixed",
      inset: 0,
      background: "rgba(15, 23, 42, 0.65)",
      display: "flex",
      justifyContent: "center",
      alignItems: "center",
      zIndex: 99999,
      padding: "20px",
    }}
  >
    <div
      onClick={(e) => e.stopPropagation()}
      style={{
        background: "#ffffff",
        padding: "28px",
        borderRadius: "16px",
        width: "100%",
        maxWidth: "650px",
        maxHeight: "85vh",
        overflowY: "auto",
        boxShadow: "0 20px 60px rgba(0,0,0,0.25)",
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
        <div>
          <span className="eyebrow">BOOKING INFORMATION</span>
          <h2 style={{ margin: "8px 0" }}>Booking Details</h2>
          <strong style={{ color: "#1677D2" }}>
            {selectedOrder.order_id || "Booking"}
          </strong>
        </div>

        <button
          type="button"
          className="icon-button"
          onClick={() => setSelectedOrder(null)}
          aria-label="Close booking details"
        >
          <X size={22} />
        </button>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
          gap: "12px",
        }}
      >
        {Object.entries(selectedOrder).map(([key, value]) => (
          <div
            key={key}
            style={{
              padding: "13px",
              background: "#f5f8fc",
              borderRadius: "9px",
              overflowWrap: "anywhere",
            }}
          >
            <small
              style={{
                display: "block",
                color: "#64748b",
                fontWeight: "700",
                marginBottom: "6px",
              }}
            >
              {key.replaceAll("_", " ").toUpperCase()}
            </small>

            <strong style={{ color: "#1e293b" }}>
              {value === null || value === undefined || value === ""
                ? "-"
                : typeof value === "object"
                ? JSON.stringify(value)
                : String(value)}
            </strong>
          </div>
        ))}
      </div>

      <button
        type="button"
        onClick={() => setSelectedOrder(null)}
        style={{
          marginTop: "22px",
          padding: "12px 24px",
          background: "#1677D2",
          color: "#ffffff",
          border: "none",
          borderRadius: "8px",
          cursor: "pointer",
          fontWeight: "700",
        }}
      >
        Close Details
      </button>
    </div>
  </div>
)}

  <div className="footer-main">
    <div className="footer-brand">
      <div className="footer-logo">
        <div className="footer-logo-icon">
          <Anchor size={24} />
        </div>
        <div>
          <h3>SMARTLOGIX<span>AI</span></h3>
          <small>GLOBAL SHIPPING INTELLIGENCE</small>
        </div>
      </div>

      <p>
        Intelligent shipping management for a connected global
        logistics network. Simplify operations, monitor shipments
        and make smarter freight decisions.
      </p>

      <div className="footer-security">
        <ShieldCheck size={17} />
        Smart logistics. Connected operations.
      </div>
    </div>

    <div className="footer-column">
      <h4>COMPANY</h4>
      <button onClick={() => navigateTo("Dashboard")}>Overview</button>
      <button onClick={() => navigateTo("Analytics")}>Business Analytics</button>
      <button onClick={() => navigateTo("Clients")}>Clients</button>
      <button onClick={() => navigateTo("Shipments")}>Shipment Management</button>
    </div>

    <div className="footer-column">
      <h4>HELP CENTER</h4>
      <button onClick={() => navigateTo("Shipment Tracking")}>Track Shipment</button>
      <button onClick={() => navigateTo("New Entry")}>Booking Assistance</button>
      <button onClick={() => navigateTo("Rate Search")}>Freight Rate Search</button>
      <button onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}>Back to Top</button>
    </div>

    <div className="footer-column">
      <h4>OUR SERVICES</h4>
      <button onClick={() => navigateTo("New Entry")}>Shipment Booking</button>
      <button onClick={() => navigateTo("Shipment Tracking")}>Cargo Tracking</button>
      <button onClick={() => navigateTo("Rate Search")}>Rate Management</button>
      <button onClick={() => navigateTo("Analytics")}>Logistics Analytics</button>
    </div>

    <div className="footer-column footer-platform">
      <h4>PLATFORM</h4>
      <div className="footer-platform-item">
        <Truck size={17} />
        <span>Shipment Operations</span>
      </div>
      <div className="footer-platform-item">
        <Globe size={17} />
        <span>Global Network</span>
      </div>
      <div className="footer-platform-item">
        <CreditCard size={17} />
        <span>Freight Intelligence</span>
      </div>
      <div className="footer-platform-item">
        <Headset size={17} />
        <span>AI Customer Assistant</span>
      </div>
    </div>
  </div>

  <div className="footer-bottom">
    <div>Â© 2026 SMARTLOGIX. All rights reserved.</div>
    <div className="footer-legal">
      <span>
        <ShieldCheck size={14} />
        Demo Platform
      </span>
      <span>
        <FileText size={14} />
        Project Demonstration
      </span>
    </div>
  </div>

  <div className="footer-disclaimer">
    SMARTLOGIX is a demonstration logistics platform.
    Shipment rates and operational information may use simulated
    project data and should not be treated as live carrier quotes.
  </div>
</footer>

      </main>

      {["admin", "client", "crm", "operations", "accounts"].includes(userRole) && (
  <AIChatbot />
)}
    </div>
  );
}

function KPI({ title, value, icon, color, note }) {
  return (
    <div className="kpi-card">
      <div className={`kpi-icon ${color}`}>{icon}</div>
      <span>{title}</span>
      <strong>{value}</strong>
      <small>{note}</small>
    </div>
  );
}

function OrderTable({ orders, onSelect }) {
  if (!orders || orders.length === 0) {
    return <p className="empty-state">No shipping orders found.</p>;
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>ORDER ID</th>
            <th>CLIENT</th>
            <th>ROUTE</th>
            <th>CONTAINER</th>
            <th>FREIGHT</th>
            <th>STATUS</th>
          </tr>
        </thead>

        <tbody>
          {orders.map((order, index) => (
            <tr
  key={order.order_id || index}
  onClick={() => onSelect?.(order)}
  style={{ cursor: "pointer" }}
  title="Click to view booking details"
>
              <td className="order-id">
                {order.order_id || "-"}
              </td>

              <td>
                {order.customer_name || order.client_name || "-"}
              </td>

              <td>
                {order.origin || "-"} → {order.destination || "-"}
              </td>

              <td>{order.container_type || "-"}</td>

              <td>{formatINR(order.freight_price)}</td>

              <td>
                <span className="status-pill">
                  {order.shipment_status || "-"}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}


function EwayBillTable({ bills, orders = [] }) {
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");

  if (!bills.length) {
    return <p className="empty-state">No E-Way Bill records found.</p>;
  }

  const filteredBills = bills.filter((bill) => {
    const status = String(
      bill.eway_bill_status || bill.status || ""
    ).trim().toLowerCase();

    const searchValue = searchTerm.trim().toLowerCase();

    const matchesSearch =
      String(bill.order_id || bill.booking_id || "")
        .toLowerCase().includes(searchValue) ||
      String(bill.eway_bill_number || "")
        .toLowerCase().includes(searchValue) ||
      String(bill.client_name || "")
        .toLowerCase().includes(searchValue);

    const matchesStatus =
      statusFilter === "All" ||
      status === statusFilter.toLowerCase();

    return matchesSearch && matchesStatus;
  });

  return (
    <div>
      <div style={{
        display: "flex",
        gap: "12px",
        flexWrap: "wrap",
        margin: "18px 0"
      }}>
        <input
          type="text"
          placeholder="Search Booking ID / E-Way Bill Number / Client"
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          style={{
            flex: "1",
            minWidth: "220px",
            padding: "12px",
            borderRadius: "8px",
            border: "1px solid #ccc"
          }}
        />

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          style={{
            minWidth: "150px",
            padding: "12px",
            borderRadius: "8px",
            border: "1px solid #ccc"
          }}
        >
          <option value="All">All Status</option>
          <option value="Generated">Generated</option>
          <option value="Pending">Pending</option>
        </select>
      </div>

      <p className="empty-state">
        Showing {filteredBills.length} of {bills.length} records
      </p>

      {filteredBills.length === 0 ? (
        <p className="empty-state">
          No matching E-Way Bill records found.
        </p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>BOOKING ID</th>
                <th>CLIENT</th>
                <th>ROUTE</th>
                <th>CONTAINER</th>
                <th>FREIGHT</th>
                <th>E-WAY BILL NUMBER</th>
                <th>STATUS</th>
                <th>GENERATED DATE</th>
              </tr>
            </thead>

            <tbody>
              {filteredBills.map((bill, index) => {
                const bookingId =
                  bill.order_id || bill.booking_id || "";

                const booking = orders.find((order) =>
                  String(order.order_id || "").trim().toLowerCase() ===
                  String(bookingId).trim().toLowerCase()
                );

                const status =
                  bill.eway_bill_status || bill.status || "-";

                return (
                  <tr key={bookingId || bill.id || index}>
                    <td className="order-id">
                      {bookingId || "-"}
                    </td>

                    <td>
                      {bill.client_name ||
                        booking?.customer_name ||
                        booking?.client_name ||
                        "-"}
                    </td>

                    <td>
                      {booking
                        ? `${booking.origin || "-"} → ${booking.destination || "-"}`
                        : "-"}
                    </td>

                    <td>
                      {booking?.container_type || "-"}
                    </td>

                    <td>
                      {booking
                        ? formatINR(booking.freight_price)
                        : "-"}
                    </td>

                    <td>
                      {bill.eway_bill_number || "-"}
                    </td>

                    <td>
                      <span className="status-pill">
                        {status}
                      </span>
                    </td>

                    <td>
                      {bill.eway_bill_generated_at
                        ? new Date(
                            bill.eway_bill_generated_at
                          ).toLocaleDateString("en-IN")
                        : "-"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}


function ShipmentManagementTable({
  orders,
  statusDrafts,
  setStatusDrafts,
  onUpdate,
  onDelete,
  savingOrder,
}) {
  if (!orders.length) {
    return (
      <p className="empty-state">
        No shipments match your search or filter.
      </p>
    );
  }

  const displayValue = (value) =>
    value === null || value === undefined || value === ""
      ? "-"
      : value;

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>BOOKING ID</th>
            <th>CLIENT NAME</th>
            <th>CLIENT CODE</th>
            <th>CONSIGNEE</th>
            <th>ORIGIN PINCODE</th>
            <th>DESTINATION</th>
            <th>DESTINATION PINCODE</th>
            <th>SERVICE TYPE</th>
            <th>ZONE</th>
            <th>BOXES</th>
            <th>WEIGHT (KG)</th>
            <th>MATERIAL TYPE</th>
            <th>FREIGHT CHARGES</th>
            <th>E-WAY BILL STATUS</th>
            <th>E-WAY BILL NUMBER</th>
            <th>CURRENT STATUS</th>
            <th>UPDATE STATUS</th>
            <th>ACTIONS</th>
          </tr>
        </thead>


        <tbody>
          {orders.map((order) => (
            <tr key={order.order_id}>
              <td className="order-id">{displayValue(order.order_id)}</td>
              <td>{displayValue(order.customer_name || order.client_name)}</td>
              <td>{displayValue(order.client_code)}</td>
              <td>{displayValue(order.consignee_name)}</td>
              <td>{displayValue(order.origin_pincode || order.origin)}</td>
              <td>{displayValue(order.destination)}</td>
              <td>{displayValue(order.destination_pincode)}</td>
              <td>{displayValue(order.shipping_type)}</td>
              <td>{displayValue(order.zone)}</td>
              <td>{displayValue(order.number_of_boxes)}</td>
              <td>
                {order.actual_weight !== null &&
                order.actual_weight !== undefined &&
                order.actual_weight !== ""
                  ? `${order.actual_weight} kg`
                  : "—"}
              </td>
              <td>{displayValue(order.material_type)}</td>
              <td>
                <strong>{formatINR(order.freight_price)}</strong>
              </td>
              <td>
                <span className="status-pill">
                  {order.eway_bill_status || "Not Required"}
                </span>
              </td>
              <td>{order.eway_bill_number || "-"}</td>
              <td>
                <span className="status-pill">
                  {displayValue(order.shipment_status)}
                </span>
              </td>
              <td>
                <select
                  value={
                    statusDrafts[order.order_id] ??
                    order.shipment_status ??
                    ""
                  }
                  onChange={(e) =>
                    setStatusDrafts((previous) => ({
                      ...previous,
                      [order.order_id]: e.target.value,
                    }))
                  }
                  className="table-status-select"
                >
                  {SHIPMENT_STATUSES.map((status) => (
                    <option key={status} value={status}>
                      {status}
                    </option>
                  ))}
                </select>
              </td>
              <td>
                <div className="shipment-action-buttons">
                  <button
                    onClick={() => onUpdate(order.order_id)}
                    disabled={savingOrder === order.order_id}
                    className="shipment-save-button"
                  >
                    {savingOrder === order.order_id ? "Saving..." : "Save"}
                  </button>
                  <button
                    onClick={() => onDelete(order.order_id)}
                    className="shipment-delete-button"
                  >
                    Delete
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FinanceInvoiceTable({ invoices = [] }) {
  return (
    <div className="finance-invoice-table" style={{ marginTop: "22px", width: "100%", maxWidth: "100%" }}>
      <div className="panel-heading">
        <div>
          <span className="eyebrow">FINANCE RECORDS</span>
          <h3>Invoice Records</h3>
        </div>

        <span className="chart-label">
          {invoices.length} Records
        </span>
      </div>

      {invoices.length === 0 ? (
        <p className="empty-state">No invoice records found.</p>
      ) : (
        <div
          style={{
            width: "100%",
            maxWidth: "100%",
            overflowX: "auto",
            overflowY: "hidden",
            WebkitOverflowScrolling: "touch",
          }}
        >
          <table
            style={{
              width: "100%",
              minWidth: "1250px",
              borderCollapse: "collapse",
              tableLayout: "auto",
              backgroundColor: "#ffffff",
              color: "#1e293b",
            }}
          >
            <thead>
              <tr>
                {[
                  "Invoice Number",
                  "Booking ID",
                  "Invoice Date",
                  "Due Date",
                  "Amount",
                  "Paid",
                  "Outstanding",
                  "Status",
                ].map((heading) => (
                  <th
                    key={heading}
                    style={{
                      padding: "14px 16px",
                      textAlign: "left",
                      whiteSpace: "nowrap",
                      borderBottom: "1px solid #e5eaf1",
                      color: "#111827",
                      fontSize: "14px",
                      fontWeight: "700",
                      backgroundColor: "#ffffff",
                    }}
                  >
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>

            <tbody>
              {invoices.map((invoice) => (
                <tr key={invoice.id || invoice.invoice_number}>
                  <td
                    style={{
                      padding: "14px 16px",
                      whiteSpace: "nowrap",
                      borderBottom: "1px solid #edf1f5",
                      backgroundColor: "#ffffff",
                      color: "#1e293b",
                      fontSize: "14px",
                      fontWeight: "600",
                    }}
                  >
                    <strong>{invoice.invoice_number || "—"}</strong>
                  </td>

                  <td
                    style={{
                      padding: "14px 16px",
                      whiteSpace: "nowrap",
                      borderBottom: "1px solid #edf1f5",
                      backgroundColor: "#ffffff",
                      color: "#1e293b",
                      fontSize: "14px",
                      fontWeight: "600",
                    }}
                  >
                    {invoice.order_id || "—"}
                  </td>

                  <td
                    style={{
                      padding: "14px 16px",
                      whiteSpace: "nowrap",
                      borderBottom: "1px solid #edf1f5",
                      backgroundColor: "#ffffff",
                      color: "#1e293b",
                      fontSize: "14px",
                      fontWeight: "600",
                    }}
                  >
                    {invoice.invoice_date || "—"}
                  </td>

                  <td
                    style={{
                      padding: "14px 16px",
                      whiteSpace: "nowrap",
                      borderBottom: "1px solid #edf1f5",
                      backgroundColor: "#ffffff",
                      color: "#1e293b",
                      fontSize: "14px",
                      fontWeight: "600",
                    }}
                  >
                    {invoice.due_date || "—"}
                  </td>

                  <td
                    style={{
                      padding: "14px 16px",
                      whiteSpace: "nowrap",
                      borderBottom: "1px solid #edf1f5",
                      backgroundColor: "#ffffff",
                      color: "#1e293b",
                      fontSize: "14px",
                      fontWeight: "600",
                    }}
                  >
                    {formatINR(invoice.total_amount)}
                  </td>

                  <td
                    style={{
                      padding: "14px 16px",
                      whiteSpace: "nowrap",
                      borderBottom: "1px solid #edf1f5",
                      backgroundColor: "#ffffff",
                      color: "#1e293b",
                      fontSize: "14px",
                      fontWeight: "600",
                    }}
                  >
                    {formatINR(invoice.paid_amount)}
                  </td>

                  <td
                    style={{
                      padding: "14px 16px",
                      whiteSpace: "nowrap",
                      borderBottom: "1px solid #edf1f5",
                      backgroundColor: "#ffffff",
                      color: "#1e293b",
                      fontSize: "14px",
                      fontWeight: "600",
                    }}
                  >
                    {formatINR(invoice.outstanding_amount)}
                  </td>

                  <td
                    style={{
                      padding: "14px 16px",
                      whiteSpace: "nowrap",
                      borderBottom: "1px solid #edf1f5",
                      backgroundColor: "#ffffff",
                      color: "#1e293b",
                      fontSize: "14px",
                      fontWeight: "600",
                    }}
                  >
                    <span className="status-pill">
                      {invoice.payment_status || "Pending"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default App;
