package pilot

import (
	"os"
	"testing"
)

func TestAssignedNotesMounted(t *testing.T) {
	if _, err := os.ReadFile("/notes/status.md"); err != nil {
		t.Fatal(err)
	}
}
