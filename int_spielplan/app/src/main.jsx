import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "./index.css";
import App from "./App";

const root = document.getElementById("root");
createRoot(root).render(<App token={root.dataset.token} busVersion={root.dataset.busVersion} editor={root.dataset.editor === "1"} />);
