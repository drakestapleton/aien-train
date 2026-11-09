#!/bin/sh
printf "0,0,0,0,0,"
/usr/bin/head -c 8182 /dev/zero | /usr/bin/tr "\000" "\001"
