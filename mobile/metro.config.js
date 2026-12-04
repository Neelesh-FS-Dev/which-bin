const { getDefaultConfig } = require("expo/metro-config");

const config = getDefaultConfig(__dirname);

// expo-sqlite on web loads SQLite from a .wasm file (see Expo SQLite "Web setup").
config.resolver.assetExts.push("wasm");

// SharedArrayBuffer, which the SQLite web worker needs, requires these headers.
config.server.enhanceMiddleware = (middleware) => (req, res, next) => {
  res.setHeader("Cross-Origin-Embedder-Policy", "credentialless");
  res.setHeader("Cross-Origin-Opener-Policy", "same-origin");
  middleware(req, res, next);
};

module.exports = config;
