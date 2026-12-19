# make && make install PREFIX=/usr   (DESTDIR is honoured)
PREFIX ?= /usr
CXXFLAGS ?= -O2 -g
FCITX := $(shell pkg-config --cflags --libs Fcitx5Core)
CORE := $(PREFIX)/lib/rime-flow/rime-flow-voice
MODEL := $(PREFIX)/share/rime-flow/voice-model

all: librimeflowvoice.so

librimeflowvoice.so: rimeflowvoice.cpp Makefile
	$(CXX) -std=c++20 -Wall -Wextra -fPIC -shared -fvisibility=hidden $(CXXFLAGS) \
	  -DRIMEFLOW_CORE='"$(CORE)"' -DRIMEFLOW_MODEL='"$(MODEL)"' -o $@ $< $(FCITX)

core:
	cd ../core && cargo build --locked --release

install: all
	install -Dm755 ../core/target/release/rime-flow-voice $(DESTDIR)$(CORE)
	install -Dm755 librimeflowvoice.so $(DESTDIR)$(PREFIX)/lib/fcitx5/librimeflowvoice.so
	install -Dm644 rimeflowvoice.conf $(DESTDIR)$(PREFIX)/share/fcitx5/addon/rimeflowvoice.conf

uninstall:
	rm -f $(DESTDIR)$(CORE) $(DESTDIR)$(PREFIX)/lib/fcitx5/librimeflowvoice.so \
	  $(DESTDIR)$(PREFIX)/share/fcitx5/addon/rimeflowvoice.conf

clean:
	rm -f librimeflowvoice.so

.PHONY: all core install uninstall clean
