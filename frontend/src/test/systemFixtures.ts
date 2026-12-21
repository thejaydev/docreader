export const readyReport = {
  status: "ready",
  checks: [
    { name: "Data folder", status: "pass", detail: "writable" },
    { name: "Database", status: "pass", detail: "schema 0002" },
    { name: "Vector store", status: "pass", detail: "ChromaDB local" },
    { name: "Embedding model", status: "pass", detail: "MiniLM cached" },
    { name: "Ollama", status: "pass", detail: "reachable" },
    { name: "Models", status: "pass", detail: "2 of 2 ready" },
  ],
};

export const notReadyReport = {
  status: "not_ready",
  checks: [
    { name: "Database", status: "pass", detail: "schema 0002" },
    {
      name: "Ollama",
      status: "fail",
      detail: "not reachable",
      remediation: "Start it with: ollama serve",
    },
  ],
};

export const modelsReport = {
  ollama_reachable: true,
  installed_ollama_models: ["llama3.2:3b", "qwen2.5:7b"],
  models: [
    { role: "answer", name: "llama3.2:3b", ready: true },
    { role: "judge", name: "qwen2.5:7b", ready: true },
    { role: "embedding", name: "sentence-transformers/all-MiniLM-L6-v2", ready: false },
  ],
};

export const configReport = {
  app_env: "local",
  answer_model: "llama3.2:3b",
  judge_model: "qwen2.5:7b",
  embedding_model: "sentence-transformers/all-MiniLM-L6-v2",
  embedding_device: "cpu",
  max_request_bytes: 1048576,
  ollama_timeout_seconds: 90,
};
