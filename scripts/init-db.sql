CREATE TABLE IF NOT EXISTS generation_history (
  id SERIAL PRIMARY KEY,
  kind VARCHAR(32) NOT NULL,
  input_json JSONB NOT NULL,
  output_json JSONB NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
