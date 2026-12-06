"""Native vector-field scope. The probe and spatial sample share one phase clock."""
import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt5.QtWidgets import QWidget

from ..experiments.vector_light import Z0, fields
from .style import ui_font


def stroke(color, width=1., style=Qt.SolidLine):
    return QPen(QColor(color), width, style, Qt.RoundCap, Qt.RoundJoin)


def arrow(p, origin, end, color, width=2., style=Qt.SolidLine):
    dx, dy = end.x()-origin.x(), end.y()-origin.y()
    length = np.hypot(dx,dy)
    if length < 1:
        return
    p.setPen(stroke(color,width,style))
    p.drawLine(origin,end)
    head = min(8., length*.27)
    dx,dy = dx/length*head,dy/length*head
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawPolygon(QPolygonF([end,end+QPointF(-dx-.45*dy,-dy+.45*dx),
                                  end+QPointF(-dx+.45*dy,-dy-.45*dx)]))
    p.setBrush(Qt.NoBrush)


def polyline(p, points, color, width, style=Qt.SolidLine):
    path = QPainterPath(points[0])
    for pos in points[1:]:
        path.lineTo(pos)
    p.setPen(stroke(color,width,style))
    p.drawPath(path)


class VectorScope(QWidget):
    parameterDragged = pyqtSignal(str,float)

    def __init__(self):
        super().__init__()
        self.params = None
        self.rail = QRectF()
        self.drag = False
        self.setMinimumHeight(180)
        self.setAccessibleName("电磁场时空视图，可拖动探针")

    def set_fields(self, params):
        self.params = params.copy()
        self.update()

    def place(self, pos):
        q = np.clip((pos.x()-self.rail.left())/self.rail.width(),0,1)
        self.parameterDragged.emit("probe",float(q*2))

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton and self.rail.contains(event.localPos()):
            self.drag=True
            self.place(event.localPos())

    def mouseMoveEvent(self,event):
        if self.drag:
            self.place(event.localPos())

    def mouseReleaseEvent(self,event):
        self.drag=False

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), Qt.black)
        v = self.params
        if v is None: return
        w,h=self.width(),self.height()
        upper=round(h*.53)
        p.setFont(ui_font(13))
        p.setPen(Qt.white)
        p.drawText(QPointF(12,21),"同一时刻的空间分布")
        p.drawText(QRectF(5,4,w-17,23),Qt.AlignRight|Qt.AlignVCenter,"传播方向 +z →")
        extent=max(v["ax"],v["ay"],1.)
        start,end=36.,w-45.
        center=upper*.54
        size=max(10.,(upper-58)/2)/extent
        def project(z,ex=0.,ey=0.):
            return QPointF(start+(end-start)*z/2-.46*size*ex, center+size*(.29*ex-.94*ey))
        eta=Z0/v["index"]
        e_show, h_show = v["vectors"]!=2, v["vectors"]!=1
        p.setPen(stroke("#545454",1))
        p.drawLine(project(0),project(2))
        for z in (0,.5,1,1.5,2):
            p.drawLine(project(z,0,-.07),project(z,0,.07))
        zz=np.linspace(0,2,113)
        ex,ey,hx,hy,_=fields(v,zz,v["time"])
        for a,b,c,show,style in ((hx*eta,hy*eta,"#9eaecc",h_show,Qt.DashLine),
                                 (ex,ey,"#f4f2f7",e_show,Qt.SolidLine)):
            if not show: continue
            points=[project(z,x,y) for z,x,y in zip(zz,a,b)]
            polyline(p,points,c,1.7,style)
            for i in range(0,len(zz),7):
                arrow(p,project(zz[i]),points[i],c,1.25,style)
        p.setPen(stroke("#bdbdbd",1,Qt.DotLine))
        px=project(v["probe"]).x()
        p.drawLine(QPointF(px,26),QPointF(px,upper-12))
        self.rail=QRectF(start,24,end-start,max(12,upper-28))
        p.setPen(Qt.white)
        p.drawText(QRectF(6,upper-22,w-12,20),Qt.AlignCenter,
                   f"探针  {v['probe']:.2f} λ      ·      t = {v['time']:.2f} T")
        p.setPen(stroke("#333333"))
        p.drawLine(QPointF(12,upper),QPointF(w-12,upper))

        # Lower portrait is an end-on view; reversing the view is a reflection.
        flip=-1 if v["observe"] else 1
        center=QPointF(w*.36,upper+(h-upper)*.52)
        radius=min(w*.20,max(10,(h-upper-30)*.42))/extent
        def end_point(x,y): return center+QPointF(flip*radius*x,-radius*y)
        for dx,dy in ((1,0),(0,1)):
            a,b=end_point(-dx*extent,-dy*extent),end_point(dx*extent,dy*extent)
            p.setPen(stroke("#484848"))
            p.drawLine(a,b)
            p.drawText(b+QPointF(4,0),"x" if dx else "y")
        ts=np.linspace(0,1,121)
        ex,ey,hx,hy,_=fields(v,v["probe"],ts)
        e,f,g,j,flux=fields(v,v["probe"],v["time"])
        if h_show:
            polyline(p,[end_point(x*eta,y*eta) for x,y in zip(hx,hy)],"#7989a4",1,Qt.DashLine)
            arrow(p,center,end_point(eta*g,eta*j),"#adbfdc",2.5,Qt.DashLine)
        if e_show:
            polyline(p,[end_point(x,y) for x,y in zip(ex,ey)],"#c5c1ca",1.2)
            arrow(p,center,end_point(e,f),"#ffffff",2.8)
        x=w*.64
        y=center.y()-24
        p.setPen(Qt.white)
        p.drawText(QPointF(x,y),("迎着光看" if flip==1 else "顺着光看"))
        for shown,color,style,title in ((e_show,"#ffffff",Qt.SolidLine,"E"),
                                        (h_show,"#adbfdc",Qt.DashLine,"ηH")):
            if shown:
                y+=19
                p.setPen(stroke(color,2,style))
                p.drawLine(QPointF(x,y-3),QPointF(x+20,y-3))
                p.setPen(Qt.white); p.drawText(QPointF(x+28,y),title)
        if v["vectors"]==0:
            y+=20
            arrow(p,QPointF(x,y-4),QPointF(x+min(49,w*.10)*flux*eta/extent**2/2,y-4),"#dfd6ea",2)
            p.setPen(Qt.white); p.drawText(QPointF(x+min(52,w*.11),y),"S  +z")


def vector_bench(s,v,r):
    z=np.linspace(0,2,85)
    x=-2.25+2.25*z
    e,f,g,j,flux=fields(v,z,v["time"])
    eta=Z0/v["index"]
    s.part("laser",-3.18,"平面波光源")
    s.beam(-2.98,-2.26,radius=.038)
    for a,b,enabled,color in ((e,f,v["vectors"]!=2,"#ffffff"),(eta*g,eta*j,v["vectors"]!=1,"#9eaecb")):
        if enabled:
            line=np.column_stack((x,.54*a,1.25+.54*b))
            s.path(line,color,width=2)
            for i in range(0,len(z),7):
                s.path([(x[i],0,1.25),line[i]],color,width=1)
    probe=-2.25+2.25*v["probe"]
    s.part("marker",(probe,-.7,.32),"场探针",radius=.07,tone="#ced8e4")
    s.scene["handles"]=[("probe",(probe,-.7,.32),(2.25,0,0))]
    s.screen(2.85,r.panels[0],"积分探测器",width=.8,height=.8)
    return "拖动探针取样。在场演化视图比较瞬时矢量与空间分布。"


SCENES={"vectorlight":vector_bench}
