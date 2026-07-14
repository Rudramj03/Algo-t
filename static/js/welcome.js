/* Welcome page: rotating quotes, entrance animations */

const quotes = [
  { quote: "The stock market is filled with individuals who know the price of everything, but the value of nothing.", author: "Philip Fisher" },
  { quote: "In investing, what is comfortable is rarely profitable.", author: "Robert Arnott" },
  { quote: "The market can remain irrational longer than you can remain solvent.", author: "John Maynard Keynes" },
  { quote: "Risk comes from not knowing what you are doing.", author: "Warren Buffett" },
  { quote: "The trend is your friend until it ends.", author: "Ed Seykota" },
  { quote: "Cut your losses short and let your profits run.", author: "Jesse Livermore" },
  { quote: "It's not whether you're right or wrong, but how much money you make when you're right and how much you lose when you're wrong.", author: "George Soros" },
  { quote: "Markets are never wrong – opinions often are.", author: "Jesse Livermore" },
  { quote: "The goal of a successful trader is to make the best trades. Money is secondary.", author: "Alexander Elder" },
  { quote: "Every battle is won before it is fought.", author: "Sun Tzu" },
  { quote: "Be fearful when others are greedy, and greedy when others are fearful.", author: "Warren Buffett" },
  { quote: "The four most dangerous words in investing are: 'This time it's different.'", author: "Sir John Templeton" },
  { quote: "Wide diversification is only required when investors do not understand what they are doing.", author: "Warren Buffett" },
  { quote: "Know what you own, and know why you own it.", author: "Peter Lynch" },
];

let quoteIdx = Math.floor(Date.now() / 1000 / 60 / 60 / 24) % quotes.length;

function rotateQuote() {
  const textEl = document.getElementById('quote-text');
  const authorEl = document.getElementById('quote-author');
  const card = document.getElementById('quote-card');
  if (!textEl || !authorEl) return;

  // Fade out
  textEl.style.transition = 'opacity 0.5s';
  authorEl.style.transition = 'opacity 0.5s';
  textEl.style.opacity = '0';
  authorEl.style.opacity = '0';

  setTimeout(() => {
    quoteIdx = (quoteIdx + 1) % quotes.length;
    const q = quotes[quoteIdx];
    textEl.textContent = q.quote;
    authorEl.textContent = '— ' + q.author;
    textEl.style.opacity = '1';
    authorEl.style.opacity = '1';

    // Restart progress bar animation
    const prog = document.getElementById('quote-progress');
    if (prog) {
      prog.style.animation = 'none';
      prog.offsetHeight; // reflow
      prog.style.animation = 'quote-progress 8s linear infinite';
    }
  }, 500);
}

// Rotate every 8 seconds
setInterval(rotateQuote, 8000);

// ── Strategy card entrance animations ────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  const cards = document.querySelectorAll('.strat-card');
  const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        const delay = entry.target.dataset.delay || 0;
        entry.target.style.transitionDelay = delay + 'ms';
        entry.target.classList.add('strat-card-visible');
      }
    });
  }, { threshold: 0.1 });
  cards.forEach(c => observer.observe(c));

  // Feature strip hover glow
  document.querySelectorAll('.feat').forEach(feat => {
    feat.addEventListener('mouseover', () => {
      feat.style.boxShadow = '0 0 20px rgba(59,130,246,0.15)';
    });
    feat.addEventListener('mouseout', () => {
      feat.style.boxShadow = '';
    });
  });
});
