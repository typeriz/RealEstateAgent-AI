# Agent Workspace

This is the main workspace page for the agent system, providing a UI to interact with various AI-powered tools for real estate tasks.

## Features

- **MLS Listing Generator**: Create professional MLS listings with compliance notes and verification checklists
- **Lead Reply Writer**: Generate professional replies to inbound leads
- **Investment Analyzer**: Calculate cap rate, cash flow, and ROI for investment properties

## Components

### 1. MLS Listing Generator
- Generates MLS descriptions, social media versions, and luxury versions
- Includes compliance notes and verification checklists
- Required fields: Address, Price, Beds, Baths, Square footage, Neighborhood highlights, Upgrades, HOA information

### 2. Lead Reply Writer
- Creates professional, copy-paste-ready replies to inbound leads
- Requires lead name, property address, agent name, and lead message

### 3. Investment Analyzer
- Calculates financial metrics for investment properties
- Includes cap rate, cash flow, cash-on-cash return, and ROI
- Requires property price, rent estimate, expenses, down payment, loan term, and interest rate

## Technical Details

The workspace uses:
- React with TypeScript
- Glassmorphism UI design
- Fetch API for backend communication
- Responsive grid layouts
- Loading states and error handling
- Copy-to-clipboard functionality

## Backend Integration

This frontend communicates with the backend API at `NEXT_PUBLIC_API_URL`. If that env var is unset, the browser falls back to the current page hostname on port `8000`, which keeps WSL-hosted frontend sessions working from Windows browsers opened on a WSL IP. The API endpoints include:
- `/health` - Health check endpoint
- `/history/recent` - Get recent history entries
- `/listings/generate` - Generate MLS listings
- `/leads/reply` - Generate lead replies
- `/investments/analyze` - Analyze investment properties
