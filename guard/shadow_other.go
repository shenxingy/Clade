//go:build !linux

package main

// Recording currently requires Linux file and process isolation.
func shadow(client, old string) {}
