#!/bin/sh
if [ -e /dev/shm/wsp-slow/smi.$1state ]; then exit 0; fi
/usr/bin/touch /dev/shm/wsp-slow/smi.$1state
/usr/bin/sleep 10
