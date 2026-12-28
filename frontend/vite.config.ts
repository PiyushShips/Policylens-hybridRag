import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vitest/config"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // The backend only answers pages from this address, so never move to another port quietly.
  server: { port: 5173, strictPort: true },
  test: { include: ["tests/unit/**/*.test.{ts,tsx}"] },
})
