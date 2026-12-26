# SPDX-License-Identifier: GPL-2.0-only
include $(TOPDIR)/rules.mk

PKG_NAME:=gx-multidial
PKG_VERSION:=1.0.0
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/gx-multidial
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Guangxi CMCC Multi-Account PPPoE & PON Identity Rotation Console
  PKGARCH:=all
  DEPENDS:=@TARGET_zte +zte-pon-core +kmod-macvlan +ppp +ppp-mod-pppoe +ip-full +uhttpd +jq
endef

define Package/gx-multidial/description
  Lightweight web console and CLI daemons for G7615AV5 GX-Lite:
  concurrent macvlan PPPoE multi-account dialing, Guangxi CMCC PON
  identity switching/rotation, and minimal Wi-Fi management via uhttpd CGI.
endef

define Package/gx-multidial/conffiles
/etc/gx-multidial/settings.conf
/etc/gx-multidial/pppoe_accounts.tsv
/etc/gx-multidial/pon_profiles.tsv
endef

define Build/Compile
	:
endef

define Package/gx-multidial/install
	$(INSTALL_DIR) $(1)/etc/gx-multidial \
		$(1)/etc/init.d \
		$(1)/etc/uci-defaults \
		$(1)/lib/upgrade/keep.d \
		$(1)/usr/lib/gx-multidial \
		$(1)/usr/sbin \
		$(1)/www/gxlite/cgi-bin
	$(INSTALL_CONF) ./files/etc/gx-multidial/settings.conf $(1)/etc/gx-multidial/settings.conf
	chmod 0600 $(1)/etc/gx-multidial/settings.conf
	$(INSTALL_CONF) ./files/etc/gx-multidial/pppoe_accounts.tsv $(1)/etc/gx-multidial/pppoe_accounts.tsv
	chmod 0600 $(1)/etc/gx-multidial/pppoe_accounts.tsv
	$(INSTALL_CONF) ./files/etc/gx-multidial/pon_profiles.tsv $(1)/etc/gx-multidial/pon_profiles.tsv
	chmod 0600 $(1)/etc/gx-multidial/pon_profiles.tsv
	$(INSTALL_DATA) ./files/lib/upgrade/keep.d/gx-multidial $(1)/lib/upgrade/keep.d/gx-multidial
	$(INSTALL_BIN) ./files/etc/init.d/gx-multidial $(1)/etc/init.d/gx-multidial
	$(INSTALL_BIN) ./files/etc/uci-defaults/99-gx-lite-web $(1)/etc/uci-defaults/99-gx-lite-web
	$(INSTALL_BIN) ./files/usr/lib/gx-multidial/ip-up $(1)/usr/lib/gx-multidial/ip-up
	$(INSTALL_BIN) ./files/usr/lib/gx-multidial/ip-down $(1)/usr/lib/gx-multidial/ip-down
	$(INSTALL_BIN) ./files/usr/sbin/gx-pppoe-ctl $(1)/usr/sbin/gx-pppoe-ctl
	$(INSTALL_BIN) ./files/usr/sbin/gx-pon-rotate $(1)/usr/sbin/gx-pon-rotate
	$(INSTALL_DATA) ./files/www/gxlite/index.html $(1)/www/gxlite/index.html
	$(INSTALL_BIN) ./files/www/gxlite/cgi-bin/api $(1)/www/gxlite/cgi-bin/api
endef

$(eval $(call BuildPackage,gx-multidial))
