(function (global) {
    'use strict';

    let cachedConfig = null;
    let configPromise = null;

    async function ensureConfig() {
        if (cachedConfig) return cachedConfig;
        if (configPromise) return configPromise;
        configPromise = (async () => {
            try {
                const res = await fetch('/api/map-tiles-config', { cache: 'no-store' });
                if (res.ok) {
                    const data = await res.json();
                    cachedConfig = {
                        provider: data?.provider === 'carto' ? 'carto' : 'osm',
                        cartoBasemapsKey: String(data?.cartoBasemapsKey || '').trim()
                    };
                    return cachedConfig;
                }
            } catch (_) {}
            cachedConfig = { provider: 'osm', cartoBasemapsKey: '' };
            return cachedConfig;
        })();
        return configPromise;
    }

    function schemeLayer() {
        const key = String(cachedConfig?.cartoBasemapsKey || global.CARTO_BASEMAPS_API_KEY || '').trim();
        if (key) {
            const url = `https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png?key=${encodeURIComponent(key)}`;
            return global.L.tileLayer(url, {
                maxZoom: 20,
                subdomains: 'abcd',
                attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>, &copy; <a href="https://carto.com/attributions">CARTO</a>'
            });
        }
        return global.L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
            maxZoom: 19,
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        });
    }

    function satelliteLayer() {
        return global.L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
            maxZoom: 19,
            attribution: 'Tiles &copy; Esri'
        });
    }

    function addBasemapLayer(map, style) {
        if (!global.L || !map) return null;
        const next = style === 'satellite' ? 'satellite' : 'scheme';
        if (map._guidebookBasemap) {
            try { map.removeLayer(map._guidebookBasemap); } catch (_) {}
        }
        const layer = next === 'satellite' ? satelliteLayer() : schemeLayer();
        layer.addTo(map);
        map._guidebookBasemap = layer;
        map._guidebookBasemapStyle = next;
        return layer;
    }

    global.GuidebookMapTiles = {
        ensureConfig,
        addBasemapLayer
    };
})(window);
