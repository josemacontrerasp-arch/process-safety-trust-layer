package proxy

import (
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"

	"github.com/rs/zerolog"

	"github.com/coal/lobstertrap/internal/audit"
	"github.com/coal/lobstertrap/internal/pipeline"
	"github.com/coal/lobstertrap/internal/policy"
)

// TestProxyMergesBackendBasePath pins the upstream fix in proxy.go: when the
// backend URL carries a base path (e.g. Gemini's /v1beta/openai), the proxy
// Director must prepend it to the incoming request path so downstream gets
// the correct fully-qualified URL.
func TestProxyMergesBackendBasePath(t *testing.T) {
	var observedPath string
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		observedPath = r.URL.Path
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"id":"x","object":"chat.completion","model":"x","choices":[{"index":0,"message":{"role":"assistant","content":"ok"}}]}`))
	}))
	defer backend.Close()

	// Append a base path to the backend URL — this is what the Gemini OAI
	// compat endpoint looks like in practice.
	backendURL := backend.URL + "/v1beta/openai"

	pol := &policy.Policy{
		Version:       "1.0",
		PolicyName:    "test",
		DefaultAction: policy.ActionAllow,
	}
	pipe := pipeline.New(pol, audit.NopLogger())
	gp, err := New(pipe, backendURL, zerolog.Nop())
	if err != nil {
		t.Fatalf("new proxy: %v", err)
	}

	frontend := httptest.NewServer(gp)
	defer frontend.Close()

	resp, err := http.Post(
		frontend.URL+"/v1/chat/completions",
		"application/json",
		strings.NewReader(`{"model":"gemini-test","messages":[{"role":"user","content":"hi"}]}`),
	)
	if err != nil {
		t.Fatalf("frontend POST: %v", err)
	}
	body, _ := io.ReadAll(resp.Body)
	resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		t.Fatalf("expected 200, got %d (body=%s)", resp.StatusCode, string(body))
	}
	if observedPath != "/v1beta/openai/v1/chat/completions" {
		t.Fatalf("expected backend to receive /v1beta/openai/v1/chat/completions, got %s", observedPath)
	}
}

// TestProxyLeavesBareBackendUnchanged guards against regression where a
// backend with no base path (e.g. http://localhost:11434 for Ollama) is
// accidentally rewritten.
func TestProxyLeavesBareBackendUnchanged(t *testing.T) {
	var observedPath string
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		observedPath = r.URL.Path
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"id":"x","object":"chat.completion","model":"x","choices":[{"index":0,"message":{"role":"assistant","content":"ok"}}]}`))
	}))
	defer backend.Close()

	parsed, _ := url.Parse(backend.URL)
	_ = parsed // sanity: backend URL has no path

	pol := &policy.Policy{Version: "1.0", PolicyName: "test", DefaultAction: policy.ActionAllow}
	pipe := pipeline.New(pol, audit.NopLogger())
	gp, err := New(pipe, backend.URL, zerolog.Nop())
	if err != nil {
		t.Fatalf("new proxy: %v", err)
	}

	frontend := httptest.NewServer(gp)
	defer frontend.Close()

	resp, err := http.Post(
		frontend.URL+"/v1/chat/completions",
		"application/json",
		strings.NewReader(`{"model":"x","messages":[{"role":"user","content":"hi"}]}`),
	)
	if err != nil {
		t.Fatalf("POST: %v", err)
	}
	resp.Body.Close()

	if observedPath != "/v1/chat/completions" {
		t.Fatalf("expected bare /v1/chat/completions, got %s", observedPath)
	}
}
