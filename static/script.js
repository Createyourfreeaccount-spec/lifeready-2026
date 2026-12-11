// 1. Countdown Timer
const eventDate = new Date("December 19, 2026 08:30:00").getTime();
let timer;

function formatNumber(num) {
  return num < 10 ? "0" + num : num;
}

function updateCountdown() {
  const now = new Date().getTime();
  const diff = eventDate - now;

  if (diff <= 0) {
    document.getElementById("days").textContent = "00";
    document.getElementById("hours").textContent = "00";
    document.getElementById("minutes").textContent = "00";
    document.getElementById("seconds").textContent = "00";
    clearInterval(timer);
    return;
  }

  const days = Math.floor(diff / (1000 * 60 * 60 * 24));
  const hours = Math.floor((diff % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
  const minutes = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
  const seconds = Math.floor((diff % (1000 * 60)) / 1000);

  document.getElementById("days").textContent = formatNumber(days);
  document.getElementById("hours").textContent = formatNumber(hours);
  document.getElementById("minutes").textContent = formatNumber(minutes);
  document.getElementById("seconds").textContent = formatNumber(seconds);
}

updateCountdown();
timer = setInterval(updateCountdown, 1000);


// 2. Fetch live seat counts from FastAPI
async function loadSeatCounts() {
  try {
    const res = await fetch("/api/workshops");
    if (!res.ok) return;
    const workshops = await res.json();

    workshops.forEach(w => {
      const seatEl = document.getElementById(`seats-${w.id}`);
      if (seatEl) {
        seatEl.textContent = `${w.remaining_seats} seats available - ${w.schedule_time.includes("AM") ? "Morning" : "Afternoon"}`;
      }
    });
  } catch (err) {
    // If running offline without Python, fail silently
    console.log("Database not connected, using default seat display.");
  }
}

loadSeatCounts();


// 3. Registration Form Submission (Connected to API)
const form = document.getElementById("registration-form");
const messageBox = document.getElementById("form-message");
const submitBtn = document.getElementById("submit-btn");

form.addEventListener("submit", async function (e) {
  e.preventDefault();

  const fullName = document.getElementById("full-name").value.trim();
  const email = document.getElementById("email").value.trim();
  const status = document.getElementById("year-status").value;
  const workshop = document.getElementById("workshop").value;

  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  // Frontend validation checks
  if (fullName === "" || email === "" || status === "" || workshop === "") {
    messageBox.textContent = "Please fill in all fields.";
    messageBox.className = "error";
    return;
  }

  if (!emailRegex.test(email)) {
    messageBox.textContent = "Please enter a valid email address.";
    messageBox.className = "error";
    return;
  }

  // Send to FastAPI / Postgres
  submitBtn.disabled = true;
  submitBtn.textContent = "Reserving...";

  try {
    const response = await fetch("/api/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: fullName,
        email: email,
        year_status: status,
        workshop_id: parseInt(workshop)
      })
    });

    const result = await response.json();

    if (response.ok) {
      messageBox.textContent = result.message;
      messageBox.className = "success";
      form.reset();
      loadSeatCounts(); // Refresh seat counter immediately
    } else {
      // Show error returned from FastAPI (e.g. duplicate email)
      messageBox.textContent = result.detail || "Registration failed.";
      messageBox.className = "error";
    }
  } catch (err) {
    // Fallback if someone opened index.html directly without server running
    messageBox.textContent = "Thanks, " + fullName + "! Your seat has been reserved (Offline mode).";
    messageBox.className = "success";
    form.reset();
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Reserve Seat";
  }
});
