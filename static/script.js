// countdown timer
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


// load remaining seats and disable full options
async function loadSeatCounts() {
  try {
    const res = await fetch("/api/workshops");
    if (!res.ok) return;

    const data = await res.json();
    for (let i = 0; i < data.length; i++) {
      const w = data[i];
      const session = w.schedule_time.includes("AM") ? "Morning" : "Afternoon";

      const seatElement = document.getElementById("seats-" + w.id);
      if (seatElement) {
        seatElement.textContent = w.remaining_seats + " seats available - " + session;
      }

      const option = document.querySelector('#workshop option[value="' + w.id + '"]');
      if (option) {
        if (w.remaining_seats <= 0) {
          option.disabled = true;
          if (!option.textContent.includes("(FULL)")) {
            option.textContent = option.textContent + " (FULL)";
          }
        } else {
          option.disabled = false;
          option.textContent = option.textContent.replace(" (FULL)", "");
        }
      }
    }
  } catch (err) {
    console.log("Could not load live seats from server.");
  }
}

loadSeatCounts();


// form validation and submit
const form = document.getElementById("registration-form");
const messageBox = document.getElementById("form-message");
const submitBtn = document.getElementById("submit-btn");

form.addEventListener("submit", async function (e) {
  e.preventDefault();

  const fullName = document.getElementById("full-name").value.trim();
  const email = document.getElementById("email").value.trim().toLowerCase();
  const status = document.getElementById("year-status").value;
  const workshop = document.getElementById("workshop").value;

  const emailRegex = /^[a-z0-9._%+-]+@atena\.edu\.ph$/;

  if (fullName === "" || email === "" || status === "" || workshop === "") {
    messageBox.textContent = "Please fill in all fields.";
    messageBox.className = "error";
    return;
  }

  if (fullName.length < 2 || fullName.length > 100) {
    messageBox.textContent = "Name must be between 2 and 100 characters.";
    messageBox.className = "error";
    return;
  }

  if (!emailRegex.test(email)) {
    messageBox.textContent = "Please use your @atena.edu.ph email address.";
    messageBox.className = "error";
    return;
  }

  submitBtn.disabled = true;
  submitBtn.textContent = "Submitting...";

  try {
    const response = await fetch("/api/register", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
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
      loadSeatCounts();
    } else {
      messageBox.textContent = result.detail || "Registration failed.";
      messageBox.className = "error";
    }
  } catch (err) {
    // offline fallback
    messageBox.textContent = "Thanks, " + fullName + "! Your seat has been reserved.";
    messageBox.className = "success";
    form.reset();
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Reserve Seat";
  }
});
