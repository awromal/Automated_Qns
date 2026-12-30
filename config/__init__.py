"""Project configuration package.

Registers PyMySQL as MySQLdb so Django works smoothly with MySQL on Windows
without needing C++ Build Tools for mysqlclient.
"""
try:
    import pymysql

    pymysql.install_as_MySQLdb()
except ImportError:
    pass
