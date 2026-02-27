// server.js - Main Express Server
const express = require('express');
const mongoose = require('mongoose');
const bcrypt = require('bcryptjs');
const jwt = require('jsonwebtoken');
const cors = require('cors');
const multer = require('multer');
const path = require('path');
require('dotenv').config();

const app = express();

// Middleware
app.use(express.json());
app.use(express.urlencoded({ extended: true }));
app.use(cors());
app.use('/uploads', express.static('uploads'));

// Database Connection
mongoose.connect(process.env.MONGODB_URI || 'mongodb://localhost:27017/bloodbridge', {
  useNewUrlParser: true,
  useUnifiedTopology: true
})
.then(() => console.log('MongoDB Connected'))
.catch(err => console.error('MongoDB Connection Error:', err));

// ==================== MODELS ====================

// User Schema
const userSchema = new mongoose.Schema({
  name: { type: String, required: true },
  email: { type: String, required: true, unique: true },
  contact: { type: String, required: true },
  username: { type: String, required: true, unique: true },
  password: { type: String, required: true },
  role: { type: String, enum: ['user', 'admin'], default: 'user' },
  createdAt: { type: Date, default: Date.now }
});

// Blood Donor Schema
const donorSchema = new mongoose.Schema({
  userId: { type: mongoose.Schema.Types.ObjectId, ref: 'User', required: true },
  fullName: { type: String, required: true },
  email: { type: String, required: true },
  phone: { type: String, required: true },
  dob: { type: Date, required: true },
  age: { type: Number, required: true },
  bloodType: { type: String, required: true },
  gender: { type: String, required: true },
  state: { type: String, required: true },
  district: { type: String, required: true },
  city: { type: String, required: true },
  documentPath: { type: String },
  medicalConditions: { type: Boolean, required: true },
  lastDonationDate: { type: Date },
  isAvailable: { type: Boolean, default: true },
  createdAt: { type: Date, default: Date.now }
});

// Blood Request Schema
const bloodRequestSchema = new mongoose.Schema({
  patientName: { type: String, required: true },
  bloodType: { type: String, required: true },
  units: { type: Number, required: true },
  hospital: { type: String, required: true },
  location: { type: String, required: true },
  contactNumber: { type: String, required: true },
  email: { type: String, required: true },
  urgency: { type: String, enum: ['Critical', 'High', 'Medium'], required: true },
  medicalCondition: { type: String, required: true },
  status: { type: String, enum: ['pending', 'verified', 'rejected', 'fulfilled'], default: 'pending' },
  requestDate: { type: Date, default: Date.now },
  userId: { type: mongoose.Schema.Types.ObjectId, ref: 'User', required: true }
});

// Contact Message Schema
const contactSchema = new mongoose.Schema({
  firstName: { type: String, required: true },
  lastName: { type: String, required: true },
  email: { type: String, required: true },
  phone: { type: String, required: true },
  subject: { type: String, required: true },
  message: { type: String, required: true },
  createdAt: { type: Date, default: Date.now }
});

// Notification Schema
const notificationSchema = new mongoose.Schema({
  userId: { type: mongoose.Schema.Types.ObjectId, ref: 'User', required: true },
  title: { type: String, required: true },
  message: { type: String, required: true },
  type: { type: String, enum: ['info', 'success', 'urgent'], default: 'info' },
  isRead: { type: Boolean, default: false },
  createdAt: { type: Date, default: Date.now }
});

// Models
const User = mongoose.model('User', userSchema);
const Donor = mongoose.model('Donor', donorSchema);
const BloodRequest = mongoose.model('BloodRequest', bloodRequestSchema);
const Contact = mongoose.model('Contact', contactSchema);
const Notification = mongoose.model('Notification', notificationSchema);

// ==================== MIDDLEWARE ====================

// Authentication Middleware
const authenticateToken = (req, res, next) => {
  const authHeader = req.headers['authorization'];
  const token = authHeader && authHeader.split(' ')[1];

  if (!token) {
    return res.status(401).json({ message: 'Access token required' });
  }

  jwt.verify(token, process.env.JWT_SECRET || 'your-secret-key', (err, user) => {
    if (err) {
      return res.status(403).json({ message: 'Invalid or expired token' });
    }
    req.user = user;
    next();
  });
};

// Admin Authentication Middleware
const authenticateAdmin = (req, res, next) => {
  if (req.user.role !== 'admin') {
    return res.status(403).json({ message: 'Admin access required' });
  }
  next();
};

// File Upload Configuration
const storage = multer.diskStorage({
  destination: (req, file, cb) => {
    cb(null, 'uploads/');
  },
  filename: (req, file, cb) => {
    cb(null, Date.now() + '-' + file.originalname);
  }
});

const upload = multer({ 
  storage: storage,
  limits: { fileSize: 10 * 1024 * 1024 }, // 10MB
  fileFilter: (req, file, cb) => {
    const allowedTypes = ['image/jpeg', 'image/png', 'application/pdf'];
    if (allowedTypes.includes(file.mimetype)) {
      cb(null, true);
    } else {
      cb(new Error('Invalid file type. Only JPEG, PNG, and PDF allowed.'));
    }
  }
});

// ==================== ROUTES ====================

// User Registration
app.post('/api/register', async (req, res) => {
  try {
    const { name, email, contact, username, password } = req.body;

    // Check if user already exists
    const existingUser = await User.findOne({ $or: [{ email }, { username }] });
    if (existingUser) {
      return res.status(400).json({ message: 'User already exists with this email or username' });
    }

    // Hash password
    const hashedPassword = await bcrypt.hash(password, 10);

    // Create new user
    const user = new User({
      name,
      email,
      contact,
      username,
      password: hashedPassword
    });

    await user.save();

    res.status(201).json({ 
      message: 'User registered successfully',
      userId: user._id 
    });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// User Login
app.post('/api/login', async (req, res) => {
  try {
    const { username, password } = req.body;

    // Find user
    const user = await User.findOne({ username });
    if (!user) {
      return res.status(401).json({ message: 'Invalid credentials' });
    }

    // Check password
    const isValidPassword = await bcrypt.compare(password, user.password);
    if (!isValidPassword) {
      return res.status(401).json({ message: 'Invalid credentials' });
    }

    // Generate JWT token
    const token = jwt.sign(
      { id: user._id, username: user.username, role: user.role },
      process.env.JWT_SECRET || 'your-secret-key',
      { expiresIn: '24h' }
    );

    res.json({
      message: 'Login successful',
      token,
      user: {
        id: user._id,
        name: user.name,
        email: user.email,
        username: user.username,
        role: user.role
      }
    });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Admin Login
app.post('/api/admin/login', async (req, res) => {
  try {
    const { username, password } = req.body;

    const user = await User.findOne({ username, role: 'admin' });
    if (!user) {
      return res.status(401).json({ message: 'Invalid admin credentials' });
    }

    const isValidPassword = await bcrypt.compare(password, user.password);
    if (!isValidPassword) {
      return res.status(401).json({ message: 'Invalid admin credentials' });
    }

    const token = jwt.sign(
      { id: user._id, username: user.username, role: user.role },
      process.env.JWT_SECRET || 'your-secret-key',
      { expiresIn: '24h' }
    );

    res.json({
      message: 'Admin login successful',
      token,
      admin: {
        id: user._id,
        name: user.name,
        username: user.username
      }
    });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Get User Profile
app.get('/api/profile', authenticateToken, async (req, res) => {
  try {
    const user = await User.findById(req.user.id).select('-password');
    if (!user) {
      return res.status(404).json({ message: 'User not found' });
    }

    const donor = await Donor.findOne({ userId: user._id });
    
    res.json({
      user,
      donor
    });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Blood Donor Registration
app.post('/api/donor/register', authenticateToken, upload.single('documentUpload'), async (req, res) => {
  try {
    const {
      fullName, email, phone, dob, age, bloodType, gender,
      state, district, city, medicalConditions
    } = req.body;

    // Check if donor already registered
    const existingDonor = await Donor.findOne({ userId: req.user.id });
    if (existingDonor) {
      return res.status(400).json({ message: 'You are already registered as a donor' });
    }

    const donor = new Donor({
      userId: req.user.id,
      fullName,
      email,
      phone,
      dob,
      age,
      bloodType,
      gender,
      state,
      district,
      city,
      documentPath: req.file ? req.file.path : null,
      medicalConditions: medicalConditions === 'true'
    });

    await donor.save();

    res.status(201).json({ 
      message: 'Donor registration successful',
      donor 
    });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Search Blood Donors
app.post('/api/donors/search', authenticateToken, async (req, res) => {
  try {
    const { bloodGroup, state, district, city, area } = req.body;

    const query = {
      bloodType: bloodGroup,
      isAvailable: true
    };

    if (state) query.state = state;
    if (district) query.district = district;
    if (city) query.city = city;

    const donors = await Donor.find(query)
      .populate('userId', 'name email')
      .select('-documentPath');

    res.json({
      count: donors.length,
      donors: donors.map(donor => ({
        id: donor._id,
        name: donor.fullName,
        bloodType: donor.bloodType,
        location: `${donor.city}, ${donor.district}, ${donor.state}`,
        lastDonation: donor.lastDonationDate,
        availability: donor.isAvailable ? 'Available' : 'Unavailable'
      }))
    });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Create Blood Request
app.post('/api/blood-request', authenticateToken, async (req, res) => {
  try {
    const {
      patientName, bloodType, units, hospital, location,
      contactNumber, email, urgency, medicalCondition
    } = req.body;

    const bloodRequest = new BloodRequest({
      userId: req.user.id,
      patientName,
      bloodType,
      units,
      hospital,
      location,
      contactNumber,
      email,
      urgency,
      medicalCondition
    });

    await bloodRequest.save();

    // Create notifications for matching donors
    const donors = await Donor.find({ 
      bloodType: bloodType,
      isAvailable: true 
    });

    const notifications = donors.map(donor => ({
      userId: donor.userId,
      title: 'Urgent Blood Request',
      message: `${patientName} needs ${bloodType} blood at ${hospital}. ${units} units required.`,
      type: urgency === 'Critical' ? 'urgent' : 'info'
    }));

    await Notification.insertMany(notifications);

    res.status(201).json({ 
      message: 'Blood request submitted successfully',
      request: bloodRequest 
    });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Get User's Blood Requests
app.get('/api/blood-requests/user', authenticateToken, async (req, res) => {
  try {
    const requests = await BloodRequest.find({ userId: req.user.id })
      .sort({ requestDate: -1 });

    res.json({ requests });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Get All Blood Requests (Admin)
app.get('/api/admin/blood-requests', authenticateToken, authenticateAdmin, async (req, res) => {
  try {
    const { status } = req.query;
    const query = status && status !== 'all' ? { status } : {};

    const requests = await BloodRequest.find(query)
      .populate('userId', 'name email')
      .sort({ requestDate: -1 });

    res.json({ requests });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Update Blood Request Status (Admin)
app.patch('/api/admin/blood-request/:id', authenticateToken, authenticateAdmin, async (req, res) => {
  try {
    const { status } = req.body;
    const request = await BloodRequest.findByIdAndUpdate(
      req.params.id,
      { status },
      { new: true }
    );

    if (!request) {
      return res.status(404).json({ message: 'Request not found' });
    }

    // Notify user about status change
    const notification = new Notification({
      userId: request.userId,
      title: `Blood Request ${status}`,
      message: `Your blood request for ${request.patientName} has been ${status}.`,
      type: status === 'verified' ? 'success' : 'info'
    });

    await notification.save();

    res.json({ 
      message: 'Request status updated',
      request 
    });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Get User Notifications
app.get('/api/notifications', authenticateToken, async (req, res) => {
  try {
    const notifications = await Notification.find({ userId: req.user.id })
      .sort({ createdAt: -1 })
      .limit(20);

    res.json({ notifications });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Mark Notification as Read
app.patch('/api/notifications/:id/read', authenticateToken, async (req, res) => {
  try {
    const notification = await Notification.findOneAndUpdate(
      { _id: req.params.id, userId: req.user.id },
      { isRead: true },
      { new: true }
    );

    if (!notification) {
      return res.status(404).json({ message: 'Notification not found' });
    }

    res.json({ message: 'Notification marked as read' });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Contact Form Submission
app.post('/api/contact', async (req, res) => {
  try {
    const { firstName, lastName, email, phone, subject, message } = req.body;

    const contact = new Contact({
      firstName,
      lastName,
      email,
      phone,
      subject,
      message
    });

    await contact.save();

    res.status(201).json({ message: 'Message sent successfully' });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Get Dashboard Statistics
app.get('/api/dashboard/stats', authenticateToken, async (req, res) => {
  try {
    const userRequests = await BloodRequest.countDocuments({ userId: req.user.id });
    const pendingRequests = await BloodRequest.countDocuments({ 
      userId: req.user.id, 
      status: 'pending' 
    });
    const isDonor = await Donor.exists({ userId: req.user.id });
    const unreadNotifications = await Notification.countDocuments({ 
      userId: req.user.id, 
      isRead: false 
    });

    res.json({
      totalRequests: userRequests,
      pendingRequests,
      isDonor: !!isDonor,
      unreadNotifications
    });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// Get Admin Dashboard Statistics
app.get('/api/admin/stats', authenticateToken, authenticateAdmin, async (req, res) => {
  try {
    const totalUsers = await User.countDocuments({ role: 'user' });
    const totalDonors = await Donor.countDocuments();
    const totalRequests = await BloodRequest.countDocuments();
    const pendingRequests = await BloodRequest.countDocuments({ status: 'pending' });
    const verifiedRequests = await BloodRequest.countDocuments({ status: 'verified' });
    const rejectedRequests = await BloodRequest.countDocuments({ status: 'rejected' });

    res.json({
      totalUsers,
      totalDonors,
      totalRequests,
      pendingRequests,
      verifiedRequests,
      rejectedRequests
    });
  } catch (error) {
    res.status(500).json({ message: 'Server error', error: error.message });
  }
});

// ==================== SERVER ====================

const PORT = process.env.PORT || 5000;

app.listen(PORT, () => {
  console.log(`Server running on port ${PORT}`);
});

// Error handling
app.use((err, req, res, next) => {
  console.error(err.stack);
  res.status(500).json({ message: 'Something went wrong!', error: err.message });
});