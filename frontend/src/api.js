
import axios from "axios";

// ----------------------------------
// API CONNECTION
// ----------------------------------

const API = axios.create({
  baseURL: "http://127.0.0.1:8002/api",
  headers: {
    "Content-Type": "application/json",
  },
});

// ----------------------------------
// AUTH TOKEN MANAGEMENT
// ----------------------------------

const TOKEN_KEY = "smartlogix_access_token";
const USER_KEY = "smartlogix_user";

export const saveAuthSession = (token, user) => {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
};

export const getAccessToken = () => {
  return localStorage.getItem(TOKEN_KEY);
};

export const getSavedUser = () => {
  try {
    const user = localStorage.getItem(USER_KEY);
    return user ? JSON.parse(user) : null;
  } catch {
    return null;
  }
};

export const clearAuthSession = () => {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
};

API.interceptors.request.use(
  (config) => {
    const token = getAccessToken();

    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    return config;
  },
  (error) => Promise.reject(error)
);

// ----------------------------------
// AUTHENTICATION APIs
// ----------------------------------

export const loginUser = async (username, password) => {
  const response = await API.post("/auth/login", {
    username,
    password,
  });

  const data = response.data;

  saveAuthSession(data.access_token, {
    username: data.username,
    full_name: data.full_name,
    role: data.role,
    must_change_password: data.must_change_password,
  });

  return data;
};

export const getMyAccount = async () => {
  const response = await API.get("/auth/me");
  return response.data;
};

export const createStaffAccount = async (userData) => {
  const response = await API.post("/auth/users", userData);
  return response.data;
};

export const logoutUser = () => {
  clearAuthSession();
};

// ----------------------------------
// SHIPMENT APIs
// ----------------------------------

export const getOrders = async () => {
  const response = await API.get("/orders/");
  return response.data;
};

export const getSummary = async () => {
  const response = await API.get("/orders/summary");
  return response.data;
};

export const getOrderById = async (orderId) => {
  const response = await API.get(
    `/orders/${encodeURIComponent(orderId)}`
  );
  return response.data;
};

export const updateShipmentStatus = async (orderId, status) => {
  const response = await API.put(
    `/orders/${encodeURIComponent(orderId)}/status`,
    null,
    { params: { status } }
  );
  return response.data;
};

export const deleteShipment = async (orderId) => {
  const response = await API.delete(
    `/orders/${encodeURIComponent(orderId)}`
  );
  return response.data;
};

// ----------------------------------
// PUBLIC SHIPMENT TRACKING
// ----------------------------------

export const publicTrackShipment = async (bookingId) => {
  const response = await API.get(
    `/orders/public-track/${encodeURIComponent(bookingId)}`
  );
  return response.data;
};

// ----------------------------------
// SHIPPING RATE SEARCH
// ----------------------------------

export const searchShippingRates = async (params) => {
  const response = await API.get("/rates/search", {
    params: {
      origin: params.origin,
      destination: params.destination,
      container_type: params.container_type,
      shipping_type: params.shipping_type,
    },
  });

  return response.data;
};

export const calculateShippingQuote = async (quoteData) => {
  const response = await API.post("/rates/quote", quoteData);
  return response.data;
};

// ----------------------------------
// CLIENT APIs
// ----------------------------------

export const getClients = async () => {
  const response = await API.get("/orders/clients/");
  return response.data;
};

export const createClient = async (clientName) => {
  const response = await API.post("/orders/clients/", {
    client_name: clientName,
  });

  return response.data;
};

// ----------------------------------
// CRM CLIENT APIs
// ----------------------------------

export const getCrmClients = async () => {
  const response = await API.get("/orders/crm/customers/");
  return response.data;
};

export const getCrmCustomers = getCrmClients;

export const getCrmCustomerBookings = async (clientEmail) => {
  const response = await API.get(
    `/orders/crm/customers/${encodeURIComponent(clientEmail)}/bookings`
  );

  return response.data;
};

export const updateCrmCustomer = async (clientEmail, clientData) => {
  const response = await API.put(
    `/orders/crm/customers/${encodeURIComponent(clientEmail)}`,
    clientData
  );

  return response.data;
};

// ----------------------------------
// PINCODE LOOKUP
// ----------------------------------

export const lookupPincode = async (pincode) => {
  const response = await API.get(
    `/orders/pincode/${encodeURIComponent(pincode)}`
  );

  return response.data;
};

// ----------------------------------
// NEW BOOKING
// ----------------------------------

export const createBooking = async (bookingData) => {
  const response = await API.post("/orders/", bookingData);
  return response.data;
};

// ----------------------------------
// IMPORT INFORMATION FILE UPLOAD
// ----------------------------------

export const uploadImportDocuments = async (orderId, files) => {
  const formData = new FormData();

  Array.from(files || []).forEach((file) => {
    formData.append("files", file);
  });

  const response = await API.post(
    `/orders/${encodeURIComponent(orderId)}/import-documents`,
    formData,
    {
      headers: {
        "Content-Type": "multipart/form-data",
      },
    }
  );

  return response.data;
};

// ----------------------------------
// E-WAY BILL MANAGEMENT APIs
// ----------------------------------

export const getEwayBills = async () => {
  const response = await API.get("/orders/eway-bills/");
  return response.data;
};

export const generateEwayBill = async (orderId) => {
  const response = await API.post(
    `/orders/${encodeURIComponent(orderId)}/eway-bill/generate`
  );

  return response.data;
};

// ----------------------------------
// PROOF OF DELIVERY APIs
// ----------------------------------

export const savePOD = async (orderId, podData) => {
  const formData = new FormData();

  formData.append("receiver_name", podData.receiver_name);
  formData.append("delivery_date", podData.delivery_date);

  if (podData.receiver_phone) {
    formData.append("receiver_phone", podData.receiver_phone);
  }

  if (podData.delivery_notes) {
    formData.append("delivery_notes", podData.delivery_notes);
  }

  if (podData.signature_data) {
    formData.append("signature_data", podData.signature_data);
  }

  if (podData.photo) {
    formData.append("photo", podData.photo);
  }

  const response = await API.post(
    `/orders/pod/${encodeURIComponent(orderId)}`,
    formData,
    {
      headers: {
        "Content-Type": "multipart/form-data",
      },
    }
  );

  return response.data;
};

export const getAllPOD = async () => {
  const response = await API.get("/orders/pod/");
  return response.data;
};

export const getPOD = async (orderId) => {
  const response = await API.get(
    `/orders/pod/${encodeURIComponent(orderId)}`
  );

  return response.data;
};

// ----------------------------------
// FINANCE MANAGEMENT APIs
// ----------------------------------

export const getInvoices = async () => {
  const response = await API.get("/finance/invoices");
  return response.data;
};

export const createInvoice = async (invoiceData) => {
  const response = await API.post("/finance/invoices", invoiceData);
  return response.data;
};

export const recordPayment = async (paymentData) => {
  const response = await API.post("/finance/payments", paymentData);
  return response.data;
};

export const getFinanceSummary = async () => {
  const response = await API.get("/finance/summary");
  return response.data;
};

// ----------------------------------
// REPORTS APIs
// ----------------------------------

export const getReportsSummary = async () => {
  const response = await API.get("/orders/reports/summary");
  return response.data;
};

export const downloadShipmentReport = async () => {
  const response = await API.get(
    "/orders/reports/export.csv",
    { responseType: "blob" }
  );

  return response.data;
};


// ----------------------------------
// AUTOMATION ALERTS APIs
// ----------------------------------

export const getAutomationAlerts = async () => {
  const response = await API.get("/automation/alerts");
  return response.data;
};

export const getAutomationHealth = async () => {
  const response = await API.get("/automation/health");
  return response.data;
};


export default API;


