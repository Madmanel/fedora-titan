#!/bin/bash
# Servidor de correo local de prueba (solo 127.0.0.1) con dos cuentas inventadas.
P=/tmp/correo-prueba; [ -f $P/run/master.pid ] && kill $(cat $P/run/master.pid) && sleep 1.5; rm -rf $P; mkdir -p $P; cd "$(dirname "$0")"
id vmail >/dev/null 2>&1 || useradd -r -s /usr/sbin/nologin vmail
printf 'marta@ejemplo.es:{PLAIN}prueba1\nmarta@taller.example:{PLAIN}prueba2\n' > $P/usuarios
# Dovecot 2.4 (Fedora 45) cambió casi toda la configuración y no entiende la de 2.3
case $(dovecot --version) in
2.3*)
cat > $P/dovecot.conf <<C
base_dir = $P/run
log_path = $P/dovecot.log
protocols = imap
listen = 127.0.0.1
ssl = no
disable_plaintext_auth = no
mail_location = maildir:$P/mail/%u
auth_mechanisms = plain login xoauth2
passdb {
  driver = oauth2
  mechanisms = xoauth2
  args = $P/oauth2.conf
}
passdb {
  driver = passwd-file
  mechanisms = plain login
  args = $P/usuarios
}
userdb {
  driver = static
  args = uid=vmail gid=vmail home=$P/mail/%u
}
C
cat > $P/oauth2.conf <<C
introspection_mode = get
introspection_url = http://127.0.0.1:8099/?token=
username_attribute = email
username_format = %u
C
;;
*)
cat > $P/dovecot.conf <<C
dovecot_config_version = 2.4.0
dovecot_storage_version = 2.4.0
base_dir = $P/run
log_path = $P/dovecot.log
protocols = imap
listen = 127.0.0.1
ssl = no
auth_allow_cleartext = yes
mail_driver = maildir
mail_path = $P/mail/%{user}
auth_mechanisms = plain login xoauth2
oauth2 {
  introspection_mode = get
  introspection_url = http://127.0.0.1:8099/?token=
  username_attribute = email
}
passdb oauth2 {
  mechanisms_filter = xoauth2
}
passdb passwd-file {
  mechanisms_filter = plain login
  passwd_file_path = $P/usuarios
}
userdb static {
  fields {
    uid = vmail
    gid = vmail
    home = $P/mail/%{user}
  }
}
C
;;
esac
cat >> $P/dovecot.conf <<C
service imap-login {
  inet_listener imap {
    port = 1143
  }
  inet_listener imaps {
    port = 0
  }
}
namespace inbox {
  inbox = yes
  mailbox Enviados {
    auto = subscribe
    special_use = \Sent
  }
  mailbox Borradores {
    auto = subscribe
    special_use = \Drafts
  }
  mailbox Archivo {
    auto = subscribe
    special_use = \Archive
  }
  mailbox Spam {
    auto = subscribe
    special_use = \Junk
  }
  mailbox Papelera {
    auto = subscribe
    special_use = \Trash
  }
}
C
mkdir -p $P/mail; chown -R vmail $P/mail; chmod 755 $P
dovecot -c $P/dovecot.conf >$P/arranque.log 2>&1 || { echo "MAL: Dovecot no arranca"; cat $P/arranque.log; tail -5 $P/dovecot.log 2>/dev/null; exit 1; }
curl -s -m 2 127.0.0.1:8099/?token=x >/dev/null || (setsid python3 smtp.py >$P/smtp.log 2>&1 &)
python3 sembrar.py
