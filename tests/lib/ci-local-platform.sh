#!/usr/bin/env bash
# Test the real platform check. Ordinary jobs target this host. The one
# deliberately incompatible job always targets the other supported system.
CI_TEST_HOST=$(uname -s)
if [[ "$CI_TEST_HOST" == Darwin ]]; then
  CI_TEST_OTHER=Linux
  CI_TEST_IMAGE=macos-latest
  CI_TEST_FOREIGN=ubuntu-latest
  CI_TEST_LABEL=macOS
  CI_TEST_OTHER_LABEL=LiNuX
  CI_TEST_OTHER_UPPER=UBUNTU-24.04
else
  CI_TEST_OTHER=Darwin
  CI_TEST_IMAGE=ubuntu-latest
  CI_TEST_FOREIGN=macos-latest
  CI_TEST_LABEL=Linux
  CI_TEST_OTHER_LABEL=macOS
  CI_TEST_OTHER_UPPER=MACOS-15
fi

# Keep quoted workflow fixtures literal, especially GitHub expressions,
# dollar signs and backticks. Substitute only the two runs-on values.
ci_test_workflow() {
  sed -e "s/runs-on: TEST_HOST/runs-on: $CI_TEST_IMAGE/g" \
      -e "s/runs-on: TEST_OTHER/runs-on: $CI_TEST_FOREIGN/g"
}
