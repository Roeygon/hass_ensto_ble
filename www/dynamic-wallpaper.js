// Dynamic Wallpaper Script for Home Assistant
// This script monitors the input_text.dashboard_wallpaper_url entity
// and updates the dashboard background when it changes

console.log('Dynamic Wallpaper Script loaded');

// Default fallback wallpaper if entity is unavailable
const DEFAULT_WALLPAPER = '/local/wallpapers/morning_clear.png';

function updateBackground() {
  const hass = document.querySelector('home-assistant')?.hass;

  if (!hass) {
    console.log('Dynamic Wallpaper: Home Assistant not ready yet');
    return false;
  }

  const wallpaperEntity = hass.states['input_text.dashboard_wallpaper_url'];

  if (!wallpaperEntity) {
    console.warn('Dynamic Wallpaper: Entity input_text.dashboard_wallpaper_url not found');
    return false;
  }

  const wallpaperUrl = wallpaperEntity.state || DEFAULT_WALLPAPER;

  // If state is empty or unavailable, use default
  if (!wallpaperUrl || wallpaperUrl === '' || wallpaperUrl === 'unavailable' || wallpaperUrl === 'unknown') {
    console.warn('Dynamic Wallpaper: Invalid wallpaper URL, using default');
    return applyBackground(DEFAULT_WALLPAPER);
  }

  console.log('Dynamic Wallpaper: Setting background to', wallpaperUrl);
  return applyBackground(wallpaperUrl);
}

// Store the last applied wallpaper to avoid unnecessary updates
let lastAppliedWallpaper = null;

function applyBackground(wallpaperUrl) {
  // Find the main view container - traverse shadow DOM
  const ha = document.querySelector('home-assistant');
  const root = ha?.shadowRoot;
  const main = root?.querySelector('home-assistant-main');
  const mainShadow = main?.shadowRoot;
  const panel = mainShadow?.querySelector('ha-panel-lovelace');
  const panelShadow = panel?.shadowRoot;
  const huiRoot = panelShadow?.querySelector('hui-root');
  const huiRootShadow = huiRoot?.shadowRoot;
  const view = huiRootShadow?.querySelector('hui-view') || huiRootShadow?.querySelector('#view');

  if (view) {
    // Apply styles immediately without preloading for iOS compatibility
    // iOS may suspend/kill preload requests when app goes to background
    const backgroundStyle = `linear-gradient(rgba(0, 0, 0, 0.4), rgba(0, 0, 0, 0.4)), url('${wallpaperUrl}')`;

    // Force style application using !important through setAttribute
    // This is more reliable on iOS WebKit than direct style property
    view.style.setProperty('background-image', backgroundStyle, 'important');
    view.style.setProperty('background-size', 'cover', 'important');
    view.style.setProperty('background-position', 'center', 'important');
    view.style.setProperty('background-repeat', 'no-repeat', 'important');
    view.style.setProperty('background-attachment', 'scroll', 'important'); // Changed from 'fixed' for iOS
    view.style.setProperty('min-height', '100vh', 'important');

    // Store marker attribute to track if background has been applied
    view.setAttribute('data-wallpaper-url', wallpaperUrl);
    lastAppliedWallpaper = wallpaperUrl;

    console.log('Dynamic Wallpaper: Background updated to', wallpaperUrl);
    return true;
  } else {
    console.warn('Dynamic Wallpaper: View element not found');
    return false;
  }
}

// Wait for Home Assistant to be fully loaded
function init() {
  if (customElements.get('home-assistant')) {
    console.log('Dynamic Wallpaper: Home Assistant custom element found');

    // Retry logic: try multiple times with increasing delays
    let retryCount = 0;
    const maxRetries = 10;

    function tryUpdate() {
      const success = updateBackground();

      if (!success && retryCount < maxRetries) {
        retryCount++;
        const delay = Math.min(1000 * retryCount, 5000); // Max 5 second delay
        console.log(`Dynamic Wallpaper: Retry ${retryCount}/${maxRetries} in ${delay}ms`);
        setTimeout(tryUpdate, delay);
      } else if (success) {
        console.log('Dynamic Wallpaper: Successfully initialized');
      } else {
        console.error('Dynamic Wallpaper: Failed to initialize after max retries');
      }
    }

    // Start trying to update
    tryUpdate();

    // Listen for state changes
    const hass = document.querySelector('home-assistant')?.hass;
    if (hass) {
      // Subscribe to state changes
      const oldStates = hass.states;
      Object.defineProperty(hass, 'states', {
        get: function() {
          return oldStates;
        },
        set: function(newStates) {
          const oldWallpaper = oldStates['input_text.dashboard_wallpaper_url']?.state;
          const newWallpaper = newStates['input_text.dashboard_wallpaper_url']?.state;

          if (oldWallpaper !== newWallpaper) {
            console.log('Dynamic Wallpaper: Detected wallpaper change');
            setTimeout(updateBackground, 200);
          }
        }
      });
    }

    // Update on view/tab changes
    window.addEventListener('location-changed', () => {
      console.log('Dynamic Wallpaper: Location changed, updating background');
      setTimeout(updateBackground, 200);
    });

    // Update when page becomes visible (iPad wake, browser tab switch, etc.)
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) {
        console.log('Dynamic Wallpaper: Page became visible, updating background');
        // Multiple retries with different delays for iOS reliability
        setTimeout(updateBackground, 100);  // Immediate
        setTimeout(updateBackground, 300);  // Quick retry
        setTimeout(updateBackground, 800);  // Final retry
      }
    });

    // Update when window gains focus (additional safety for iPad wake)
    window.addEventListener('focus', () => {
      console.log('Dynamic Wallpaper: Window gained focus, updating background');
      setTimeout(updateBackground, 100);
      setTimeout(updateBackground, 500);
    });

    // iOS-specific: Listen for pageshow event (fires when navigating back or waking)
    window.addEventListener('pageshow', (event) => {
      console.log('Dynamic Wallpaper: Pageshow event triggered');
      setTimeout(updateBackground, 100);
      setTimeout(updateBackground, 400);
    });

    // Monitor for background style removal (check every 3 seconds)
    // This catches cases where iOS WebKit removes the background
    setInterval(() => {
      const ha = document.querySelector('home-assistant');
      const root = ha?.shadowRoot;
      const main = root?.querySelector('home-assistant-main');
      const mainShadow = main?.shadowRoot;
      const panel = mainShadow?.querySelector('ha-panel-lovelace');
      const panelShadow = panel?.shadowRoot;
      const huiRoot = panelShadow?.querySelector('hui-root');
      const huiRootShadow = huiRoot?.shadowRoot;
      const view = huiRootShadow?.querySelector('hui-view') || huiRootShadow?.querySelector('#view');

      if (view) {
        const currentBg = view.style.getPropertyValue('background-image');
        // If background is missing or empty, reapply it
        if (!currentBg || currentBg === '' || currentBg === 'none') {
          console.warn('Dynamic Wallpaper: Background missing, reapplying...');
          updateBackground();
        }
      }
    }, 3000);

    // Watch for DOM mutations in the hui-root shadow DOM
    // This catches when views are recreated/replaced (common in iOS app)
    function setupMutationObserver() {
      const ha = document.querySelector('home-assistant');
      const root = ha?.shadowRoot;
      const main = root?.querySelector('home-assistant-main');
      const mainShadow = main?.shadowRoot;
      const panel = mainShadow?.querySelector('ha-panel-lovelace');
      const panelShadow = panel?.shadowRoot;
      const huiRoot = panelShadow?.querySelector('hui-root');
      const huiRootShadow = huiRoot?.shadowRoot;

      if (huiRootShadow) {
        const observer = new MutationObserver((mutations) => {
          // Check if hui-view was added or modified
          for (const mutation of mutations) {
            if (mutation.type === 'childList' || mutation.type === 'attributes') {
              console.log('Dynamic Wallpaper: DOM mutation detected, updating background');
              setTimeout(updateBackground, 100);
              break;
            }
          }
        });

        observer.observe(huiRootShadow, {
          childList: true,
          subtree: true,
          attributes: true,
          attributeFilter: ['style']
        });

        console.log('Dynamic Wallpaper: MutationObserver set up successfully');
      } else {
        // Retry if hui-root isn't ready yet
        setTimeout(setupMutationObserver, 1000);
      }
    }

    setupMutationObserver();

    // Update periodically as a fallback (every 5 minutes)
    setInterval(updateBackground, 300000);
  } else {
    console.log('Dynamic Wallpaper: Waiting for Home Assistant...');
    setTimeout(init, 100);
  }
}

// Start initialization
init();
