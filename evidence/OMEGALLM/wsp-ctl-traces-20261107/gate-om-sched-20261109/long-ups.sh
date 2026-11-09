#!/bin/sh
printf "ups.status: "
/usr/bin/head -c 8180 /dev/zero | /usr/bin/tr "\000" "\001"
