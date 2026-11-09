#!/bin/sh
/usr/bin/date +%s.%N >> /dev/shm/wsp-slow/gl-g.log
if [ -e /dev/shm/wsp-slow/gl-g.state ]; then printf "1, 2, 3.0, 40, 1000, P8\n"; exit 0; fi
/usr/bin/touch /dev/shm/wsp-slow/gl-g.state
/usr/bin/sleep 10
