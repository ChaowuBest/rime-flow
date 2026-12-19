# make core && make install                 for the current user, no root needed
# make core && make install PREFIX=/usr     for everyone (DESTDIR is honoured)
PREFIX ?= $(HOME)/.local
CXXFLAGS ?= -O2 -g
FCITX := $(shell pkg-config --cflags --libs Fcitx5Core)
CORE := $(PREFIX)/lib/rime-flow/rime-flow-voice
MODEL := $(PREFIX)/share/rime-flow/voice-model
ADDON := $(PREFIX)/lib/rime-flow/librimeflowvoice

all: librimeflowvoice.so

librimeflowvoice.so: rimeflowvoice.cpp Makefile .prefix
	$(CXX) -std=c++20 -Wall -Wextra -fPIC -shared -fvisibility=hidden $(CXXFLAGS) \
	  -DRIMEFLOW_CORE='"$(CORE)"' -DRIMEFLOW_MODEL='"$(MODEL)"' -o $@ $< $(FCITX)

# The paths are compiled in, so another PREFIX needs another build.
.prefix: FORCE
	@echo "$(PREFIX)" | cmp -s - $@ || echo "$(PREFIX)" > $@

core:
	cd ../core && cargo build --locked --release

install: all
	install -Dm755 ../core/target/release/rime-flow-voice $(DESTDIR)$(CORE)
	install -Dm755 librimeflowvoice.so $(DESTDIR)$(ADDON).so
	install -Dm644 rimeflowvoice.conf $(DESTDIR)$(PREFIX)/share/fcitx5/addon/rimeflowvoice.conf
	sed -i "s|^Library=.*|Library=$(ADDON)|" $(DESTDIR)$(PREFIX)/share/fcitx5/addon/rimeflowvoice.conf

uninstall:
	rm -f $(DESTDIR)$(CORE) $(DESTDIR)$(ADDON).so \
	  $(DESTDIR)$(PREFIX)/share/fcitx5/addon/rimeflowvoice.conf

clean:
	rm -f librimeflowvoice.so .prefix

.PHONY: FORCE all core install uninstall clean
