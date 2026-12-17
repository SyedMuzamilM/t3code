.PHONY: test
build/voice-listen-v2: native/Listen.swift native/Info.plist
	@mkdir -p build
	xcrun swiftc -swift-version 5 -O -framework AVFoundation -framework Speech \
		-Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker native/Info.plist \
		native/Listen.swift -o $@

test:
	python3 -B -m unittest discover -v
