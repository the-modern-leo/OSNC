from tornado.web import RequestHandler,Application,url
from tornado.template import Loader
from app.IPAMHandler import IPAMDetailsHandler, IPAMHandler

class MainHandler(RequestHandler):
    def get(self):
        self.render("MainPage.html", title="NetRunner")
class VlanHandler(RequestHandler):
    def get(self):
        items = ["1", "2", "3"]
        self.render("VlanHomePage.html", title="Vlans",items=items)

app = Application([
    url(r"/", MainHandler),
    url(r"/Vlans", VlanHandler, name="Vlans"),
    url(r"/IPAM/([\d\.]+)/(\d{1,2})", IPAMDetailsHandler, name="IPAMDetails"),
    url(r"/IPAM", IPAMHandler, name="IPAM"),
    ],autoreload=True,debug=True)