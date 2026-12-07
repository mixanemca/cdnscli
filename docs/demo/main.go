//go:build vhs_demo

// The demo launcher runs the normal CLI against loopback-only fixtures.
package main

import (
	"errors"
	"log"
	"net/http"
	"net/url"
	"os"

	"github.com/mixanemca/cdnscli/cmd"
)

type demoTransport struct {
	api       *url.URL
	transport *http.Transport
}

func (d demoTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	// The Reg.ru SDK uses the default transport, but its factory does not
	// expose a base URL override. Keep the original path and request body.
	if req.URL.Host == "api.reg.ru" && req.URL.Scheme == "https" {
		req = req.Clone(req.Context())
		req.URL.Scheme = d.api.Scheme
		req.URL.Host = d.api.Host
		req.Host = d.api.Host
	}
	if req.URL.Scheme != d.api.Scheme || req.URL.Host != d.api.Host {
		return nil, errors.New("demo: refusing request outside the local API")
	}
	return d.transport.RoundTrip(req)
}

func main() {
	api, err := url.Parse(os.Getenv("CLOUDFLARE_BASE_URL"))
	if err != nil || api.Scheme != "http" || api.Hostname() != "127.0.0.1" {
		log.Fatal("demo: a loopback API URL is required")
	}
	transport := http.DefaultTransport.(*http.Transport).Clone()
	transport.Proxy = nil
	http.DefaultTransport = demoTransport{api: api, transport: transport}
	cmd.Execute()
}
